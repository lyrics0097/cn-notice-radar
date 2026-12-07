"""Keyword and regular-expression rule matching engine."""

from __future__ import annotations

import re

from .models import FilterRule, NoticeItem


class RuleEngine:
    """Evaluates whether a NoticeItem matches include/exclude keyword and regex rules."""

    @staticmethod
    def _merge_rules(global_rule: FilterRule, source_rule: FilterRule) -> FilterRule:
        return FilterRule(
            include_keywords=list(dict.fromkeys([*global_rule.include_keywords, *source_rule.include_keywords])),
            exclude_keywords=list(dict.fromkeys([*global_rule.exclude_keywords, *source_rule.exclude_keywords])),
            include_regex=list(dict.fromkeys([*global_rule.include_regex, *source_rule.include_regex])),
            exclude_regex=list(dict.fromkeys([*global_rule.exclude_regex, *source_rule.exclude_regex])),
            match_in_ocr=global_rule.match_in_ocr and source_rule.match_in_ocr,
        )

    def evaluate(
        self,
        item: NoticeItem,
        global_rule: FilterRule | None = None,
        source_rule: FilterRule | None = None,
    ) -> tuple[bool, list[str]]:
        rule = self._merge_rules(global_rule or FilterRule(), source_rule or FilterRule())
        haystack = item.searchable_text(include_ocr=rule.match_in_ocr)
        haystack_lower = haystack.lower()

        # 1. Exclude checks take precedence
        for kw in rule.exclude_keywords:
            if kw and kw.lower() in haystack_lower:
                return False, []
        for pattern in rule.exclude_regex:
            if pattern and re.search(pattern, haystack, flags=re.IGNORECASE):
                return False, []

        # 2. If no include criteria configured, accept everything not excluded
        has_include_filters = bool(rule.include_keywords or rule.include_regex)
        if not has_include_filters:
            return True, ["*"]

        hits: list[str] = []
        for kw in rule.include_keywords:
            if kw and kw.lower() in haystack_lower:
                hits.append(kw)
        for pattern in rule.include_regex:
            if pattern and re.search(pattern, haystack, flags=re.IGNORECASE):
                hits.append(f"re:{pattern}")

        return bool(hits), list(dict.fromkeys(hits))
