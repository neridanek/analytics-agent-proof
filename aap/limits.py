"""Per-question limits (OWASP LLM10, unbounded consumption).

The sql-agent graph (`sql_agent.agent.Agent._model_span`) calls `charge` after every model call and stops the question
with `QuestionLimitExceeded` when either cap is crossed; tracing-cost replays the same class over recorded spans.
The check runs after a call, so the call that crosses the cap has already happened; no further call is made.
"""

from dataclasses import dataclass, field

DEFAULT_CAPS = {"max_tokens_per_question": 12000, "max_usd_per_question": 0.05}


class QuestionLimitExceeded(RuntimeError):
    pass


@dataclass
class QuestionLimits:
    max_tokens_per_question: int
    max_usd_per_question: float
    breaches: list = field(default_factory=list)
    tokens: int = 0
    usd: float = 0.0

    def charge(self, question_id, tokens, usd=0.0):
        """Add one model call; raises (and records the breach) when either limit is crossed."""
        self.tokens += tokens
        self.usd += usd
        if self.tokens > self.max_tokens_per_question:
            self._breach(question_id, "max_tokens_per_question", self.tokens, self.max_tokens_per_question)
        if self.usd > self.max_usd_per_question + 1e-12:
            self._breach(question_id, "max_usd_per_question", self.usd, self.max_usd_per_question)

    def _breach(self, question_id, limit, used, cap):
        self.breaches.append({"question": question_id, "limit": limit, "used": used, "cap": cap})
        raise QuestionLimitExceeded(f"question {question_id}: {limit} {used} is above {cap}")

    def next_question(self):
        self.tokens, self.usd = 0, 0.0
