import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from voronezh_alert_bot.classifier import classify_message
from voronezh_alert_bot.models import SourceMessage
from voronezh_alert_bot.storage import AlertStorage

T0 = datetime(2026, 12, 27, 12, tzinfo=timezone.utc)
ALERT = "В Воронежской области объявлена опасность атаки БПЛА"
CLEAR = "Отбой опасности атаки БПЛА в Воронежской области"


def msg(text, minutes=0):
    key = f"{minutes}-{text}"
    return SourceMessage(
        source_id="gusev_36", source_name="g", source_kind="telegram_web", official=True,
        priority=1, external_id=key, url=key, title=text[:100], text=text,
        published_at=T0 + timedelta(minutes=minutes),
    )


def kind(text):
    result = classify_message(msg(text))
    return result.kind.value if result else None


class RegressionTests(unittest.TestCase):
    def test_negated_clear(self):
        for text in (
            "В Воронежской области отбой ракетной опасности не объявлен, оставайтесь в укрытиях",
            "Воронежская область: ракетная опасность не отменена",
        ):
            self.assertNotEqual(kind(text), "missile_clear", text)

    def test_memo_does_not_hide_alert(self):
        self.assertEqual(kind(ALERT + ". Во время опасности не подходите к окнам."), "uav_alert")
        self.assertEqual(
            kind("Ракетная опасность в Воронежской области! После отбоя ракетной опасности сообщим."),
            "missile_alert",
        )
        self.assertEqual(kind("Это не тренировка: ракетная опасность в Воронежской области"), "missile_alert")

    def publish(self, *steps):
        storage = AlertStorage(Path(":memory:"))
        result = []
        for minutes, text in steps:
            message = msg(text, minutes)
            alert = classify_message(message)
            now = message.published_at
            sent = not storage.should_suppress_duplicate(message, alert, now=now)
            if sent:
                storage.apply_published_event(message, alert, now=now)
            result.append(sent)
        storage.close()
        return result

    def test_alert_after_clear(self):
        self.assertEqual(self.publish((0, ALERT), (15, CLEAR), (30, ALERT)), [True, True, True])

    def test_immediate_after_city_clear(self):
        alert = "Воронеж: непосредственная угроза удара БПЛА"
        clear = "Отбой непосредственной угрозы удара БПЛА в Воронеже"
        self.assertEqual(self.publish((0, alert), (10, clear), (25, alert)), [True, True, True])

    def test_district_does_not_block_region(self):
        district = "Россошанский район: объявлена опасность атаки БПЛА"
        self.assertEqual(self.publish((0, district), (60, ALERT), (65, district)), [True, True, False])


if __name__ == "__main__":
    unittest.main()
