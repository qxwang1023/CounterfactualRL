"""Check the reported contrasts and classifications against the portable four-cell extract."""
from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.write_view import measure, payload, require


def categories(data, h):
    """For each fixed-record contrast, partition outcomes using the original direction test."""
    cutoff = data["plan"]["material"]
    groups = data["groups"][str(h)]["all"]
    rows = [measure(next(y for y in e["points"] if y["h"] == h))
            for e in data["events"].values()]
    result = {}
    for name, suffix in (("FM","_M"), ("FR","_R"), ("F","")):
        counts = [0]*5
        for row in rows:
            a, b = row["D"], row[name]
            if abs(a) >= cutoff:
                index = 2 if abs(b) < cutoff else int(a*b < 0)
            else:
                index = 3 if abs(b) >= cutoff else 4
            counts[index] += 1
        require(sum(counts) == groups["events"] and
                sum(counts[:2]) == groups["counts"]["eligible"+suffix] and
                counts[1] == groups["counts"]["opposite"+suffix],
                "inconsistent threshold crossing")
        result[name] = counts
    return result


def table(doc, prefix):
    lines = doc.splitlines()
    start, = (i for i,line in enumerate(lines) if line.startswith("|"+prefix+"|"))
    entries = []
    for line in lines[start+2:]:
        if not line.startswith("|"):
            break
        entries.append([part.strip().strip("*") for part in line.strip("|").split("|")])
    return entries


def compare(value, actual):
    """Use exact counts and signed percentages, with only final-digit rounding allowed."""
    clean = value.replace("−", "-")
    if isinstance(actual, list):
        require(clean.startswith("[") and clean.endswith("]"), "interval delimiters")
        return sum(compare(token.strip(), x) for token, x in zip(clean[1:-1].split(","), actual, strict=True))
    if type(actual) is int:
        require(clean == str(actual), f"wrong count {value}, expected {actual}")
    elif clean.startswith("<"):
        require(0 <= actual*100 < float(clean[1:]), f"invalid upper bound {value}")
    elif "." in clean:
        places = len(clean.split(".")[1])
        require(places >= 3 and abs(actual*100-float(clean)) <= .5*10**(-places)+1e-12,
                f"wrong rounding {value}, expected {actual*100}")
    else:
        require(clean == "0" and abs(actual) <= 1e-12, f"wrong zero {value}, expected {actual}")
    return 1


def audit(doc, data):
    groups = data["groups"]
    primary = groups[str(data["plan"]["primary"])]
    current = primary["all"]
    n = 0
    for row, key in zip(table(doc, "对比"), ("D", "FM", "FR", "F", "E", "abs_EM", "abs_ER", "abs_E"),
                        strict=True):
        _, est, interval = row
        n += compare(est, current["mean"][key])
        n += compare(interval, current["ci95"][key])
    for row, h in zip(table(doc, "观察时距 h"), data["plan"]["horizons"], strict=True):
        g = groups[str(h)]["all"]
        values = [h, g["mean"]["D"], g["mean"]["F"], g["mean"]["abs_E"], g["ci95"]["abs_E"],
                  *(g["counts"][k] for k in ("zero_D","zero_E","large","opposite","opposite_now"))]
        n += sum(compare(token, x) for token,x in zip(row,values,strict=True))
    for row, key in zip(table(doc, "128 步的类别"), ("D","FM","FR","F","E"), strict=True):
        counts = current["signs"][key]
        values = [counts[k] for k in ("positive","negative","small","zero")]
        n += sum(compare(token,x) for token,x in zip(row[1:],values,strict=True))
    for row, (key, values) in zip(table(doc, "固定方式"),
                                  categories(data,data["plan"]["primary"]).items(), strict=True):
        require(row[0].replace("_","") == key,"wrong fixed-stream label")
        n += sum(compare(token,x) for token,x in zip(row[1:],values,strict=True))
    for row, name in zip(table(doc, "地图"), (*data["plan"]["maps"], "all"), strict=True):
        stats = primary[name]
        q = stats["quantiles"]["event_q"]
        values = [stats["events"], stats["mean"]["abs_E"], stats["ci95"]["abs_E"],
                  q["0.5"], q["0.95"], q["0.99"], q["1"], stats["counts"]["large"]]
        n += sum(compare(token,x) for token,x in zip(row[1:],values,strict=True))
    return n


def supplement(data):
    """Render only the descriptive tables backed by the archived 016–018 extract."""
    extra = data["evidence"]
    require(extra is not None, "need the secondary extract")

    def pp(x, signed=False):
        if abs(x) <= 1e-12:
            return "0"
        if abs(x)*100 < .001:
            return f"{100*x:+.2e}".replace("-", "−") if signed or x < 0 else "<0.001"
        return (f"{100*x:+.3f}" if signed else f"{100*x:.3f}").replace("-", "−")

    def interval(values):
        return "["+", ".join(pp(v) for v in values)+"]"

    def line(*values):
        return "|"+"|".join(map(str,values))+"|"

    pathways = [
        line("重复时距 h","配对","逐路径绝对误差","逐路径 95% 区间","位置内平均后取绝对值","位置内 95% 区间","大偏差次数"),
        "|---:|---|---:|---:|---:|---:|---:|",
    ]
    n = data["repeats"]["n"]*len(data["events"])
    for h in ("16","128","512"):
        for key,label in (("primary","主"),("reverse","次")):
            g = extra["census"][h][key]
            avg, ci = g["mean"], g["ci95"]
            tail = avg["large"]*n
            require(abs(tail-round(tail)) <= 1e-8, "non-integral count")
            pathways.append(line(h,label,pp(avg["abs_E"]),interval(ci["abs_E"]),
                                 pp(avg["abs_mean_E"]),interval(ci["abs_mean_E"]),round(tail)))
    nearby = [line("相邻时距 h","平均绝对误差","大偏差位置数"), "|---:|---:|---:|"]
    for h in ("127","128","129"):
        g = extra["time"]["summary"]["all"]["sensitivity"][h]
        nearby.append(line(h,pp(g["abs_E"]),g["large"]))
    cases = [
        line("事后个例","平均 D","平均 F","逐条绝对误差","平均后取绝对值","D 实质正向","D 实质负向","大偏差","实质反向"),
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for label in ("largest","opposite","positive","zero"):
        key = data["examples"][label]
        row = extra["conditional"]["positions"][key]
        avg, counts = row["means"], row["counts"]
        cases.append(line(key, pp(avg["D"],True),pp(avg["F"],True),pp(avg["abs_E"]),
                          pp(avg["abs_mean_E"]),*(counts[k] for k in
                            ("positive_D","negative_D","large","opposite"))))
    return ["\n".join(lines) for lines in (pathways,nearby,cases)]


def verify(data):
    doc = (ROOT/"docs/write-results.md").read_text(encoding="utf-8")
    print(audit(doc, data), "numeric entries in paid-write results tables match the display")
    if data.get("evidence"):
        for snippet in supplement(data):
            require(doc.count(snippet)==1, "missing or stale table "+snippet.split("|")[1])
        print("Three additional tables match the 016–018 display extract")


def verify_split():
    """Also check the post hoc split table when the local deletion receipts are available."""
    from lab.storage import digest, read
    from tools.write_runtime import batch, check_stop
    check_stop()
    with batch() as guard:
        base = ROOT/".local/write-split"
        src, other = (read(base/name) for name in ("summary.json","deletion.json"))
        require(all(r["sha256"] == digest(r["result"]) for r in (src,other)) and
                other["result"]["source"] == src["sha256"], "wrong split receipts")
        doc = (ROOT/"docs/write-results.md").read_text(encoding="utf-8")
        n = 0
        for row,h in zip(table(doc,"主配对时距"),(16,128,512),strict=True):
            guard()
            step, magnitude, halves, single = row
            ref = src["result"]["groups"][str(h)]["primary"]
            second = other["result"]["groups"][str(h)]["primary"]["means"]
            require(all(abs(v["mean"]-second[k]) <= 1e-12 for k,v in ref.items()),
                    "different deletion score")
            n += compare(step,h)+compare(magnitude,second["abs_mean_E"])
            for token,k in ((halves,"odd_even"),(single,"leave_one")):
                mean, bounds = token.split(" ",1)
                n += compare(mean,second[k])+compare(bounds,ref[k]["ci95"])
        print(n,"numeric entries match the two split-score calculations")
    check_stop()


if __name__ == "__main__":
    if sys.argv[1:] == ["--supplement"]:
        print("\n\n".join(supplement(payload())))
    elif sys.argv[1:] == ["--split"]:
        verify_split()
    else:
        verify(payload())
