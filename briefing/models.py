"""브리핑 데이터 모양 (요약 결과, 증시 영향 항목, 사용량)."""

from __future__ import annotations

from dataclasses import dataclass, field

@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0
    model: str = ""

    def cost_usd(self, llm_cfg: dict) -> float:
        if llm_cfg.get("provider", "gemini") == "gemini":
            return 0.0  # 무료 한도 안에서 사용
        return (self.input_tokens * llm_cfg["price_input_per_million"]
                + self.output_tokens * llm_cfg["price_output_per_million"]) / 1_000_000


@dataclass
class SummaryItem:
    headline: str
    summary: str = ""                                  # 제목 모음 모드에서 쓰는 소개문
    points: list[str] = field(default_factory=list)    # AI 3줄 요약
    links: list[dict] = field(default_factory=list)    # [{"name": 언론사, "url": 링크}]
    tag: str = ""
    published: str = ""                                # 기사가 처음 올라온 시간 (한국 시간 ISO, 예: 2026-12-09T06:30)
    prev: str = ""                                     # (이슈 추적) AI가 고른 어제 이슈 번호 "P3"
    change: str = ""                                   # (이슈 추적) 전날 대비 변동 한 줄
    ongoing_day: int = 0                               # (이슈 추적) 2 이상이면 '진행 중 · N일차'
    chain: str = ""                                    # (이슈 추적) 같은 이슈 묶음 표시 "처음 나온 날#번호"
    history: list[dict] = field(default_factory=list)  # (이슈 추적) 지난 일차들 [{"date","day","headline","points","change"}] - 화면용, JSON엔 저장 안 함

    @property
    def outlet_count(self) -> int:
        return len({l["name"] for l in self.links})

    @property
    def verified(self) -> bool:
        """서로 다른 언론사 2곳 이상이 보도했으면 '복수 출처'."""
        return self.outlet_count >= 2


@dataclass
class MarketItem:
    text: str
    direction: str
    sectors: str
    links: list[dict] = field(default_factory=list)
    tickers: str = ""      # 관련 종목/티커
    horizon: str = ""      # 단기 / 중기
    risk: str = ""         # 반대 변수/리스크 한 줄


@dataclass
class Briefing:
    top3: list[SummaryItem]
    sections: list[dict]          # [{"id", "name", "items": [SummaryItem]}]
    ai_used: bool
    model: str = ""               # 누가(어떤 AI 모델로) 요약했는지
    summarized_at: str = ""       # 언제 요약했는지 (한국 시간)
    market_overview: str = ""
    market_items: list[MarketItem] = field(default_factory=list)
    market_flow: str = ""         # 시세 숫자로 본 시장 전체 흐름 (AI 해석 1~2문장)
    tokens: dict = field(default_factory=dict)   # {"in": 입력 토큰, "out": 출력 토큰, "estimated": 추정치인지}
