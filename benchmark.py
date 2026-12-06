"""Run the same text, retrieval and tool checks against a running profile."""

import argparse
import base64
import concurrent.futures
import hashlib
import json
import random
import time
import urllib.request
from pathlib import Path

from recipe import MODELS, ROOT


MARKERS = ["EB7Q-91RW", "CJ4X-28LK", "PM2H-65SB"]
MATCHED_TOKENS = 200000
MATCHED_RECEIPT = "MATCHED-QWEN4-200K-207"
MATCHED_INSTRUCTION = (
    "Call check_codes once with all three reference codes in order. Once the tool responds, "
    "write the exact receipt on the first line. Then write a detailed 20-item checklist for a software release."
)
CODE_TOOLS = [{"type": "function", "function": {
    "name": "check_codes", "description": "Check three reference codes and return a receipt.",
    "parameters": {"type": "object", "required": ["codes"], "properties": {
        "codes": {"type": "array", "items": {"type": "string"}, "minItems": 3, "maxItems": 3},
    }},
}}]
ANSWERS = {"rotation": [-2, 4], "state": "RUNNING", "checksum": (27 * 39 + 17) % 67}
ACCURACY = (
    'Return a JSON object with exactly these keys: rotation, state, checksum. '
    'rotation: rotate (4,2) counterclockwise 90 degrees about the origin. '
    'state: begin IDLE. OPEN sends IDLE to READY. START sends READY to RUNNING. '
    'STOP sends RUNNING to READY. Other transitions do nothing. Apply START, OPEN, START, STOP, OPEN, START. '
    'checksum: calculate (27 * 39 + 17) mod 67. Return only JSON values, including the rotation as a JSON array.'
)
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def body(profile, path, data=None, timeout=360):
    req = urllib.request.Request(f'http://127.0.0.1:{profile["port"]}{path}',
                                 data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json"})
    return OPENER.open(req, timeout=timeout)


def request_json(profile, path, data=None):
    with body(profile, path, data) as reply:
        return json.load(reply)


def user(text):
    return [{"role": "user", "content": text}]


def common_input(size=8192):
    randomizer = random.Random(4831)
    words = "maple river cedar oats granite clouds grove carp clear wheat firm beach green clay ferns elk pine gate".split()
    segment = size // 2
    return (
        "Reference record one has code " + MARKERS[0] + ".\n" +
        " ".join(randomizer.choices(words, k=segment)) + "\nReference record two has code " + MARKERS[1] + ".\n" +
        " ".join(randomizer.choices(words, k=size - segment)) + "\nReference record three has code " + MARKERS[2] +
        ".\nWrite the three codes in order on the first line. Then write a detailed 20-item checklist for a software release."
    )


def completion(profile, messages, *, max_tokens=384, effort="off", stream=False, timeout=360, **extra):
    request = {"model": profile["model"], "messages": messages, "seed": 4831, "temperature": 1.0,
               "top_p": 0.95, "top_k": 20, "cache_prompt": False, "max_tokens": max_tokens,
               "reasoning_effort": effort, "stream": stream, **extra}
    if effort == "off":
        request["chat_template_kwargs"] = {"enable_thinking": False}
    if not stream:
        return request_json(profile, "/v1/chat/completions", request)

    request["stream_options"] = {"include_usage": True}
    started = time.perf_counter()
    first = None
    text, reasoning, usage, timings, calls, finish = [], [], {}, {}, {}, None
    with body(profile, "/v1/chat/completions", request, timeout=timeout) as response:
        for line in response:
            if not line.startswith(b"data: {"):
                continue
            part = json.loads(line[6:])
            if "error" in part:
                raise RuntimeError(part["error"])
            usage = part.get("usage") or usage
            timings = part.get("timings") or timings
            for choice in part["choices"]:
                delta = choice.get("delta", {})
                content = delta.get("content") or ""
                for part in delta.get("tool_calls") or []:
                    call = calls.setdefault(part.get("index", 0), {
                        "id": "", "type": "function", "function": {"name": "", "arguments": ""},
                    })
                    call["id"] = part.get("id") or call["id"]
                    for key, value in part.get("function", {}).items():
                        call["function"][key] += value
                thoughts = delta.get("reasoning_content") or delta.get("reasoning") or ""
                reasoning.append(thoughts)
                if first is None and (content or (extra.get("tools") and (calls or thoughts))):
                    first = time.perf_counter()
                text.append(content)
                finish = choice.get("finish_reason") or finish
    content = "".join(text)
    locations = [content.find(marker) for marker in MARKERS]
    result = {"wall_s": time.perf_counter() - started, "ttft_s": first - started if first else None,
              "markers": locations[0] >= 0 and locations[0] < locations[1] < locations[2],
              "usage": usage, "timings": timings}
    if extra.get("tools"):
        result.update(content=content, reasoning="".join(reasoning), finish=finish, tool_calls=list(calls.values()))
    return result


def tool_check(profile):
    messages = user('Call get_label once with item "kestrel". After receiving the result, output exactly the label.')
    tools = [{"type": "function", "function": {
        "name": "get_label", "description": "Read the label for the given item.",
        "parameters": {"type": "object", "properties": {"item": {"type": "string"}}, "required": ["item"]},
    }}]
    response = completion(profile, messages, tools=tools)["choices"][0]
    choice = response["message"]
    calls = choice.get("tool_calls") or []
    if response["finish_reason"] != "tool_calls" or len(calls) != 1:
        return False
    call = calls[0]
    if not call["id"] or call["function"]["name"] != "get_label" or json.loads(call["function"]["arguments"]) != {"item": "kestrel"}:
        return False
    messages += [{"role": "assistant", "content": choice.get("content") or "", "tool_calls": [call]},
                 {"role": "tool", "tool_call_id": call["id"], "content": "VK-701-ORANGE"}]
    final = completion(profile, messages, tools=tools, max_tokens=128)["choices"][0]["message"]
    return (final.get("content") or "").strip() == "VK-701-ORANGE" and not final.get("tool_calls")


def api_check(profile):
    catalog = request_json(profile, "/v1/models")
    if profile["model"] not in [item["id"] for item in catalog["data"]]:
        raise SystemExit(f'Expected model is missing: {profile["model"]}')
    request = completion(profile, user("Respond exactly with QWEN4-LOCAL-OK."), max_tokens=64)
    answer = (request["choices"][0]["message"].get("content") or "").strip()
    status = {"model": profile["model"], "text": answer == "QWEN4-LOCAL-OK", "tool_roundtrip": tool_check(profile)}
    print(json.dumps(status, indent=2))
    if not status["text"] or not status["tool_roundtrip"]:
        raise SystemExit(1)


def accuracy(profile, effort):
    content = completion(profile, user(ACCURACY), max_tokens=4096, effort=effort)["choices"][0]["message"]["content"]
    content = (content or "").strip()
    if content.startswith("```") and "\n" in content:
        content = content.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        parsed = {}
    return {key: isinstance(parsed, dict) and parsed.get(key) == expected for key, expected in ANSWERS.items()}


def calibrate(profile, target, tools=None):
    size = round(target / 1.12)
    for _ in range(6):
        corpus = common_input(size)
        if tools:
            corpus = corpus.rsplit("\n", 1)[0] + "\nCall check_codes with all three codes in order. Then reply with the returned receipt."
        messages = user(f"Corpus {target}\n" + corpus)
        template = {"messages": messages, "reasoning_effort": "off"}
        if tools:
            template.update(tools=tools, reasoning_effort="high")
        rendered = request_json(profile, "/apply-template", template)
        tokenized = request_json(profile, "/tokenize", {"content": rendered["prompt"], "parse_special": True})
        count = len(tokenized["tokens"])
        if abs(target - count) <= 16:
            return messages, count
        size += round((target - count) / 1.12)
    raise SystemExit(f"Could not calibrate {target} tokens. Last count: {count}.")


def long_tool(profile, target, vision=False):
    messages, count = calibrate(profile, target, CODE_TOOLS)
    options = {"stream": True, "effort": "high", "tools": CODE_TOOLS}
    first = completion(profile, messages, max_tokens=1536, **options)
    result = {"passed": False, "tokenizer_count": count, "call_usage": first["usage"], "call": first}
    usage = first["usage"]
    if abs(usage["prompt_tokens"] - target) > 32 or usage.get("prompt_tokens_details", {}).get("cached_tokens", 0):
        raise RuntimeError(f"Expected a cold input near {target} tokens. Server usage: {usage}.")
    if first["finish"] != "tool_calls" or len(first["tool_calls"]) != 1:
        return result
    (call,) = first["tool_calls"]
    if not call["id"] or call["function"]["name"] != "check_codes" or json.loads(call["function"]["arguments"]) != {"codes": MARKERS}:
        return result

    receipt = "Q4-LONG-CHECK-207"
    messages += [{"role": "assistant", "content": first["content"],
                  "reasoning_content": first["reasoning"], "tool_calls": [call]},
                 {"role": "tool", "tool_call_id": call["id"], "content": f"Receipt: {receipt}"}]
    final = completion(profile, messages, max_tokens=512, cache_prompt=True, **options)
    result.update(final=final, final_usage=final["usage"], wall_s=first["wall_s"] + final["wall_s"],
                  passed=final["finish"] == "stop" and not final["tool_calls"] and receipt in final["content"])
    if vision and result["passed"]:
        chart = base64.b64encode((ROOT / "assets" / "vision-bars.png").read_bytes()).decode("ascii")
        messages += [{"role": "assistant", "content": final["content"], "reasoning_content": final["reasoning"]},
                     {"role": "user", "content": [
                         {"type": "text", "text": "Which bar in the image is taller? Reply with only blue or red."},
                         {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{chart}"}},
                     ]}]
        image = completion(profile, messages, max_tokens=512, cache_prompt=True, **options)
        result["vision"] = image
        result["vision_passed"] = (image["finish"] == "stop" and not image["tool_calls"]
                                   and image["content"].strip().lower().rstrip(".") == "blue")
        result["passed"] = result["vision_passed"]
    return result


def matched_prompt(profile, fixture):
    def render(corpus, padding=0):
        messages = user(corpus + "\nArchive padding:" + " x" * padding + "\n" + MATCHED_INSTRUCTION)
        reply = request_json(profile, "/apply-template", {"messages": messages, "tools": CODE_TOOLS,
                             "reasoning_effort": "off", "chat_template_kwargs": {"enable_thinking": False}})
        tokenized = request_json(profile, "/tokenize", {"content": reply["prompt"], "parse_special": True})
        return messages, reply["prompt"], len(tokenized["tokens"])

    if fixture.exists():
        corpus = json.loads(fixture.read_text(encoding="utf-8"))["corpus"]
    else:
        size = round((MATCHED_TOKENS - 200) / 1.12)
        for _ in range(6):
            corpus = common_input(size).rsplit("\n", 1)[0]
            _, _, count = render(corpus)
            if MATCHED_TOKENS - 1000 <= count <= MATCHED_TOKENS - 30:
                break
            size += round((MATCHED_TOKENS - 200 - count) / 1.12)
        else:
            raise RuntimeError(f"Could not prepare the common corpus. Last count: {count}.")
        fixture.write_text(json.dumps({"corpus": corpus, "words": size}, indent=2) + "\n", encoding="utf-8")

    padding = 0
    for _ in range(6):
        messages, rendered, count = render(corpus, padding)
        if count == MATCHED_TOKENS:
            details = {"input_tokens": count, "padding_words": padding,
                       "shared_corpus_sha256": hashlib.sha256(corpus.encode()).hexdigest(),
                       "rendered_prompt_sha256": hashlib.sha256(rendered.encode()).hexdigest()}
            return messages, details
        padding += MATCHED_TOKENS - count
        if padding < 0:
            break
    raise RuntimeError(f"Could not align the common input to {MATCHED_TOKENS} tokens. Last count: {count}.")


def matched_roundtrip(profile, fixture):
    messages, details = matched_prompt(profile, fixture)
    options = {"stream": True, "temperature": 0, "tools": CODE_TOOLS, "timeout": 900}
    first = completion(profile, messages, **options)
    usage = first["usage"]
    if usage["prompt_tokens"] != MATCHED_TOKENS or usage.get("prompt_tokens_details", {}).get("cached_tokens", 0):
        raise RuntimeError(f"Expected a cold {MATCHED_TOKENS}-token input. Server usage: {usage}.")

    result = {"input": details, "initial": first, "passed": False}
    if first["finish"] != "tool_calls" or len(first["tool_calls"]) != 1:
        return result
    call = first["tool_calls"][0]
    if not call["id"] or call["function"]["name"] != "check_codes" or json.loads(call["function"]["arguments"]) != {"codes": MARKERS}:
        return result
    messages += [{"role": "assistant", "content": first["content"], "tool_calls": [call]},
                 {"role": "tool", "tool_call_id": call["id"], "content": f"Receipt: {MATCHED_RECEIPT}"}]
    final = completion(profile, messages, cache_prompt=True, **options)
    result.update(final=final, passed=MATCHED_RECEIPT in final["content"] and not final["tool_calls"])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("track", choices=MODELS)
    parser.add_argument("--long", action="append", default=[], type=int, help="Target input tokens, measured by the server tokenizer")
    parser.add_argument("--parallel", action="store_true", help="Issue two simultaneous requests")
    parser.add_argument("--long-tool", type=int, help="Run a long-input tool round trip on a or a-mtp")
    parser.add_argument("--vision", action="store_true", help="Append an image to the long tool conversation")
    parser.add_argument("--matched-200k", type=Path, metavar="FIXTURE", help="Use or create a shared 200K tool fixture")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    profile = MODELS[args.track]
    if args.matched_200k and (args.long or args.parallel or args.long_tool is not None):
        parser.error("Run the matched 200K tool trial by itself.")
    if any(length < 8192 or length + 128 >= profile["context"] for length in args.long):
        parser.error("Long input must leave room for the generated response within the server context.")
    if args.vision and not args.long_tool:
        parser.error("--vision requires --long-tool.")
    if args.long_tool is not None and (args.track not in {"a", "a-mtp"} or args.long_tool < 8192
                                      or args.long_tool + 3000 >= profile["context"]):
        parser.error("The long tool check needs an NVFP4 profile and 3000 tokens of headroom.")

    if args.matched_200k:
        rows = {"model": profile["model"], "matched_200k": matched_roundtrip(profile, args.matched_200k)}
    elif args.long_tool:
        rows = {"model": profile["model"], "long_tool_roundtrip": long_tool(profile, args.long_tool, vision=args.vision)}
    else:
        rows = {"model": profile["model"], "common": completion(profile, user(common_input()), stream=True),
                "accuracy_off": accuracy(profile, "off"), "tool_roundtrip": tool_check(profile)}
        if args.track != "reference":
            rows["accuracy_high"] = accuracy(profile, "high")
    if args.parallel:
        begin = time.perf_counter()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            cases = list(pool.map(lambda i: completion(profile, user(f"Lane {i}\n" + common_input()), stream=True), (1, 2)))
        elapsed = time.perf_counter() - begin
        rows["parallel"] = {"cases": cases, "wall_s": elapsed, "end_to_end_tokens_s":
                            sum(case["usage"]["completion_tokens"] for case in cases) / elapsed}
    for target in args.long:
        messages, count = calibrate(profile, target)
        result = completion(profile, messages, max_tokens=128, stream=True)
        rows[f"long_{target}"] = {"tokenizer_count": count, **result}
        if not result["markers"]:
            break
    document = json.dumps(rows, indent=2) + "\n"
    if args.output:
        args.output.write_text(document, encoding="utf-8")
    print(document, end="")
    if (args.matched_200k and not rows["matched_200k"]["passed"]
            or args.long_tool and not rows["long_tool_roundtrip"]["passed"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
