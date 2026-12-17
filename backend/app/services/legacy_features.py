"""Safe utility and legacy command support for the Turso/Groq rebuild."""
from __future__ import annotations

import ast
import operator
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx

_SAFE_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod, ast.Pow: operator.pow,
    ast.UAdd: operator.pos, ast.USub: operator.neg,
}


def safe_calculate(expression: str) -> float:
    """Evaluate arithmetic only; never execute Python expressions."""
    if len(expression) > 100:
        raise ValueError("Expression is too long.")
    tree = ast.parse(expression, mode="eval")

    def visit(node):
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_OPS:
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 8:
                raise ValueError("Exponent is too large.")
            result = _SAFE_OPS[type(node.op)](left, right)
            if abs(result) > 1e15:
                raise ValueError("Result is too large.")
            return result
        if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_OPS:
            return _SAFE_OPS[type(node.op)](visit(node.operand))
        raise ValueError("Only basic arithmetic is allowed.")
    return visit(tree)


def convert_units(value: float, source: str, target: str) -> float:
    source, target = source.lower(), target.lower()
    conversions = {
        ("c", "f"): lambda x: x * 9 / 5 + 32,
        ("f", "c"): lambda x: (x - 32) * 5 / 9,
        ("km", "mi"): lambda x: x * 0.621371,
        ("mi", "km"): lambda x: x * 1.60934,
        ("kg", "lbs"): lambda x: x * 2.20462,
        ("lbs", "kg"): lambda x: x / 2.20462,
        ("m", "ft"): lambda x: x * 3.28084,
        ("ft", "m"): lambda x: x / 3.28084,
    }
    fn = conversions.get((source, target))
    if not fn:
        raise ValueError("Supported pairs: C/F, km/mi, kg/lbs, m/ft.")
    return fn(value)


async def weather(city: str) -> str:
    api_key = os.getenv("WEATHER_API_KEY", "").strip()
    if not api_key:
        return "Weather is not configured yet. Add WEATHER_API_KEY to the backend environment."
    async with httpx.AsyncClient(timeout=8.0) as client:
        response = await client.get(
            "https://api.openweathermap.org/data/2.5/weather",
            params={"q": city, "appid": api_key, "units": "metric"},
        )
        if response.status_code == 404:
            return f"I couldn't find the city: {city}."
        response.raise_for_status()
        data = response.json()
    main = data.get("main", {})
    condition = (data.get("weather") or [{}])[0].get("description", "unknown")
    return f"Weather in {data.get('name', city)}: {main.get('temp', '?')}°C, {condition}. Feels like {main.get('feels_like', '?')}°C."


async def cricket(team: str = "") -> str:
    api_key = os.getenv("CRICKET_API_KEY", "").strip()
    if not api_key:
        return "Live cricket is not configured. Add CRICKET_API_KEY to the backend environment."
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.get(
            "https://api.cricapi.com/v1/currentMatches",
            params={"apikey": api_key, "offset": 0},
        )
        response.raise_for_status()
        payload = response.json()
    if payload.get("status") != "success" or not isinstance(payload.get("data"), list):
        return "Cricket data is temporarily unavailable."
    matches = []
    for match in payload["data"]:
        status = str(match.get("status") or "").lower()
        if any(word in status for word in ("won", "lost", "draw", "tie", "abandoned", "no result", "scheduled", "upcoming")):
            continue
        teams = match.get("teams") if isinstance(match.get("teams"), list) else []
        title = " vs ".join(str(item) for item in teams) or str(match.get("name") or "Match")
        if team and team.lower() not in title.lower():
            continue
        lines = [title]
        for score in match.get("score") or []:
            if isinstance(score, dict):
                inning = str(score.get("inning") or "Innings")
                lines.append(f"{inning}: {score.get('r', '?')}/{score.get('w', '?')} ({score.get('o', '?')} overs)")
        if match.get("status"):
            lines.append(str(match["status"]))
        matches.append("\n".join(lines))
    return "🏏 LIVE CRICKET\n\n" + "\n\n".join(matches[:5]) if matches else "No live cricket matches found right now."


async def handle_utility_command(text: str) -> str | None:
    command, _, argument = text.strip().partition(" ")
    command = command.lower()
    argument = argument.strip()

    if command == "/time":
        return datetime.now(ZoneInfo("Asia/Kolkata")).strftime("India time: %I:%M %p")
    if command == "/date":
        return datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%A, %d %B %Y")
    if command == "/quote":
        return "Small steps every day still move you forward."
    if command == "/motivate":
        return "Keep learning one concept at a time. Consistent practice builds real skill."
    if command == "/explain":
        return "Explain this in simple, step-by-step language: " + argument if argument else "Usage: /explain topic"
    if command == "/calc":
        try:
            result = safe_calculate(argument)
            return f"Answer: {result:g}"
        except (SyntaxError, ValueError, ZeroDivisionError, OverflowError):
            return "Invalid calculation. Use basic arithmetic, for example: /calc (12 + 8) * 3"
    if command == "/convert":
        parts = argument.split()
        if len(parts) != 3:
            return "Usage: /convert 10 km mi (also C F, kg lbs, m ft)"
        try:
            result = convert_units(float(parts[0]), parts[1], parts[2])
            return f"{parts[0]} {parts[1]} = {result:.2f} {parts[2]}"
        except ValueError as exc:
            return str(exc)
    if command == "/weather":
        if not argument:
            return "Usage: /weather city name"
        try:
            return await weather(argument)
        except (httpx.HTTPError, ValueError):
            return "Weather lookup failed. Please check the city and try again."
    if command in {"/cricket", "/live", "/score"}:
        team = argument if command == "/score" else ""
        try:
            return await cricket(team)
        except (httpx.HTTPError, ValueError):
            return "Cricket data is temporarily unavailable. Please try again."
    if command == "/quiz":
        return (
            "🧠 Quick quiz\n\nWhich language is commonly used for AI and data science?\n"
            "A) HTML\nB) Python\nC) CSS\nD) SQL\n\nReply: /answer B"
        )
    if command == "/answer":
        answer = argument.strip().lower()
        if answer not in {"a", "b", "c", "d"}:
            return "Usage: /answer A, B, C or D"
        return "Correct! Python is widely used for AI and data science. 🎉" if answer == "b" else "Not quite. The correct answer is B) Python."
    return None
