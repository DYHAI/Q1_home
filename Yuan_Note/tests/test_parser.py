import unittest
from datetime import datetime, timedelta, timezone

from Yuan_Note.backend.parser import (
    ParseError,
    display_datetime,
    format_note_feedback,
    normalize_llm_meeting,
    normalize_llm_note,
    parse_note,
    summarize_meeting_fallback,
)


CST = timezone(timedelta(hours=8))
NOW = datetime(2026, 12, 15, 10, 0, tzinfo=CST)


class ParserTest(unittest.TestCase):
    def parse(self, text, now=NOW):
        return parse_note(text, now, "Asia/Shanghai")

    def test_user_example_gym_reminder(self):
        result = self.parse("小元小元，提醒我下午三点钟去健身。")
        self.assertEqual(result["task"], "去健身")
        self.assertEqual(result["due_at"], "2026-12-15T15:00:00+08:00")
        self.assertEqual(result["due_display"], "今天 15:00")
        self.assertEqual(result["kind"], "reminder")
        self.assertIn("健康", result["tags"])

    def test_user_example_jd_relative_reminder(self):
        result = self.parse("小元小元，提醒我等会在京东上进行买菜。")
        self.assertEqual(result["task"], "在京东上进行买菜")
        self.assertEqual(result["due_at"], "2026-12-15T10:30:00+08:00")
        self.assertIn("购物", result["tags"])
        self.assertIn("家庭", result["tags"])

    def test_tomorrow_morning(self):
        result = self.parse("提醒我明天上午九点给老师交作业")
        self.assertEqual(result["task"], "给老师交作业")
        self.assertEqual(result["due_at"], "2026-12-16T09:00:00+08:00")
        self.assertEqual(result["due_display"], "明天 09:00")

    def test_reminder_without_time_becomes_checklist_item(self):
        result = self.parse("记一下要买牛奶和鸡蛋")
        self.assertEqual(result["task"], "要买牛奶和鸡蛋")
        self.assertIsNone(result["due_at"])
        self.assertEqual(result["kind"], "checklist")
        self.assertEqual(result["due_display"], "未设置时间")

    def test_past_clock_without_explicit_day_rolls_to_tomorrow(self):
        result = self.parse("提醒我上午八点开会")
        self.assertEqual(result["due_at"], "2026-12-16T08:00:00+08:00")
        self.assertEqual(result["task"], "开会")

    def test_bare_afternoon_hour(self):
        result = self.parse("提醒我三点半取快递")
        self.assertEqual(result["task"], "取快递")
        self.assertEqual(result["due_at"], "2026-12-15T15:30:00+08:00")

    def test_duration_and_one_and_half_hours(self):
        self.assertEqual(
            self.parse("提醒我半小时后关火")["due_at"],
            "2026-12-15T10:30:00+08:00",
        )
        result = self.parse("提醒我一个半小时后取快递")
        self.assertEqual(result["task"], "取快递")
        self.assertEqual(result["due_at"], "2026-12-15T11:30:00+08:00")

    def test_weekday_and_next_week(self):
        friday = self.parse("提醒我周五下午两点半提交周报")
        self.assertEqual(friday["task"], "提交周报")
        self.assertEqual(friday["due_at"], "2026-12-18T14:30:00+08:00")

        next_friday = self.parse("提醒我下周五上午十点交材料")
        self.assertEqual(next_friday["task"], "交材料")
        self.assertEqual(next_friday["due_at"], "2026-12-25T10:00:00+08:00")

    def test_month_day_and_tonight(self):
        result = self.parse("提醒我12月20日晚上八点给妈妈打电话")
        self.assertEqual(result["task"], "给妈妈打电话")
        self.assertEqual(result["due_at"], "2026-12-20T20:00:00+08:00")

        tonight = self.parse("提醒我今晚八点吃药")
        self.assertEqual(tonight["due_at"], "2026-12-15T20:00:00+08:00")

    def test_time_at_beginning_before_request_verb(self):
        result = self.parse("在下午三点提醒我去健身")
        self.assertEqual(result["task"], "去健身")
        self.assertEqual(result["due_at"], "2026-12-15T15:00:00+08:00")

    def test_explicit_today_in_the_past_stays_past_for_immediate_reminder(self):
        late_now = datetime(2026, 12, 15, 16, 0, tzinfo=CST)
        result = self.parse("提醒我今天下午三点去健身", now=late_now)
        self.assertEqual(result["due_at"], "2026-12-15T15:00:00+08:00")

    def test_timezone_conversion_from_utc_now(self):
        utc_now = datetime(2026, 12, 15, 2, 0, tzinfo=timezone.utc)
        result = self.parse("提醒我下午三点开会", now=utc_now)
        self.assertEqual(result["due_at"], "2026-12-15T15:00:00+08:00")

    def test_missing_task_is_rejected(self):
        with self.assertRaises(ParseError):
            self.parse("提醒我下午三点")
        with self.assertRaises(ParseError):
            self.parse("   ")

    def test_display_and_feedback(self):
        self.assertEqual(
            display_datetime(datetime(2026, 12, 16, 9, 0, tzinfo=CST), NOW),
            "明天 09:00",
        )
        feedback = format_note_feedback(
            {
                "task": "去健身",
                "due_at": "2026-12-15T07:00:00+00:00",
                "due_display": "今天 15:00",
            }
        )
        self.assertEqual(self.parse("小元小元，提醒我下午三点钟去健身。")["task"], "去健身")
        self.assertEqual(feedback, "已记录：去健身。我会在今天 15:00 提醒你。")

    def test_normalize_llm_note(self):
        result = normalize_llm_note(
            "明天健身",
            {
                "task": "去健身",
                "due_at": "2026-12-16T07:00:00Z",
                "priority": "high",
                "tags": ["健康", "健康", "计划"],
            },
            NOW,
            "Asia/Shanghai",
        )
        self.assertEqual(result["due_at"], "2026-12-16T07:00:00+00:00")
        self.assertEqual(result["due_display"], "明天 15:00")
        self.assertEqual(result["priority"], "high")
        self.assertEqual(result["tags"], ["健康", "计划"])
        self.assertEqual(result["parser"], "llm")

    def test_fallback_meeting_summary_extracts_structured_items(self):
        lines = [
            {"speaker": "小王", "text": "决定周五前完成原型"},
            {"speaker": "小李", "text": "我负责联系供应商"},
        ]
        result = summarize_meeting_fallback("周会", lines, NOW, "Asia/Shanghai")
        self.assertEqual(result["participants"], ["小王", "小李"])
        self.assertIn("决定周五前完成原型", result["decisions"])
        self.assertEqual(len(result["action_items"]), 2)
        contact = next(item for item in result["action_items"] if "供应商" in item["task"])
        self.assertEqual(contact["owner"], "小李")
        self.assertEqual(result["transcript"], lines)

    def test_llm_meeting_keeps_original_transcript(self):
        lines = [{"speaker": "小王", "text": "决定周五发布"}]
        result = normalize_llm_meeting(
            "周会",
            lines,
            {
                "summary": "确认周五发布。",
                "decisions": ["周五发布"],
                "action_items": [
                    {
                        "task": "准备发布说明",
                        "owner": "小王",
                        "due_at": "2026-12-18T10:00:00+08:00",
                    }
                ],
            },
            NOW,
            "Asia/Shanghai",
        )
        self.assertEqual(result["summary"], "确认周五发布。")
        self.assertEqual(result["transcript"], lines)
        self.assertEqual(result["action_items"][0]["due_display"], "12月18日 10:00")


if __name__ == "__main__":
    unittest.main()
