"""Track bounded summary stages and source coverage."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SummaryCoverage:
    processed: int
    omitted: int
    cited: int
    total: int
    resource_limited: bool = False

    def note(self) -> str:
        note = (
            f"Phạm vi tóm tắt: đã xử lý {self.processed}/{self.total} đoạn; "
            f"bỏ qua {self.omitted}; {self.cited} đoạn được dẫn nguồn trong câu trả lời."
        )
        if self.resource_limited:
            note += (
                " Có nội dung bị dừng hoặc bỏ qua do giới hạn tài nguyên; "
                "mức bao quát có thể chưa đầy đủ."
            )
        return note
