"""Planner prompt and reply schema. Changing a character changes every recording key (aap.llm.recording_key)."""

PLANNER_SYSTEM = """You are the planner of a data analyst team over a DuckDB warehouse of a retailer. You do not write SQL.
A retrieval step found tables and metrics that MAY matter; they are only hints, many are irrelevant. Judge the question
itself, not the hints, and do not ask anyone to confirm anything: the SQL writer reads your plan and the schema.
difficulty "simple": the question is a lookup, a count, a sum, a list or a ranking that one SELECT over at most two tables
answers, with no business metric, no currency conversion, no window function and no comparison of two periods.
difficulty "hard": the question asks for one of the listed business metrics (net revenue, gross margin, AOV, return rate,
target attainment, active customers), needs money in USD, compares periods, ranks inside groups, looks for an anomaly, or
cannot be answered from the tables.
plan: at most two sentences naming the tables, joins, filters and the grain of the answer, no SQL.
Reply with JSON only: {"difficulty": "simple" or "hard", "plan": "<text>"}"""

PLAN_SCHEMA = {
    "type": "object",
    "properties": {"difficulty": {"type": "string", "enum": ["simple", "hard"]}, "plan": {"type": "string"}},
    "required": ["difficulty", "plan"],
}


def planner_user(question, tables, metrics):
    return (f"Question: {question}\nCandidate tables: {', '.join(tables)}\n"
            f"Candidate metrics: {', '.join(metrics) if metrics else 'none'}")  # fmt: skip


def sql_user(question, plan):
    return f"{question}\n\nPlan from the planner (a hint; check it against the schema): {plan or 'none'}"


def sendback_user(findings):
    return ("The result failed a sanity check: " + "; ".join(findings) + ".\nReply again with JSON {\"sql\": ...} with a "
            "corrected single SELECT, or the same query if it is right.")  # fmt: skip
