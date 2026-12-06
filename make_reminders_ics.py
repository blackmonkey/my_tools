import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from icalendar import Alarm, Calendar, Event
from lunar_python import Lunar, Solar

DEFAULT_EMOJI = {"生日": "🎂", "纪念日": "💍", "忌日": "🕯️"}


def solar_to_lunar_md(d: date):
    """公历日期 -> (农历月, 农历日, 农历中文描述)"""
    lunar = Solar.fromYmd(d.year, d.month, d.day).getLunar()
    return (
        lunar.getMonth(),  # 负数表示闰月
        lunar.getDay(),
        f"{lunar.getMonthInChinese()}月{lunar.getDayInChinese()}",
    )


def get_solar_date_for_lunar_year(
    lunar_year: int, lunar_month: int, lunar_day: int
) -> date | None:
    """获取指定农历年在对应农历月日的公历日期（兼容闰月与大小月）"""
    # 1. 月份：出生在闰月时，当年有同名闰月就用闰月，否则回退到平月
    try:
        Lunar.fromYmd(lunar_year, lunar_month, 1)
        target_month = lunar_month
    except Exception:
        target_month = abs(lunar_month)

    # 2. 日期：三十日在小月不存在时，回退到二十九
    days_to_try = [lunar_day, 29] if lunar_day == 30 else [lunar_day]

    for d in days_to_try:
        try:
            s = Lunar.fromYmd(lunar_year, target_month, d).getSolar()
            return date(s.getYear(), s.getMonth(), s.getDay())
        except Exception as e:
            print(f"   [调试警告] 农历{lunar_year}年{target_month}月{d}日 转换失败: {e}")

    return None


def add_alarms(event: Event, icon: str, text: str) -> None:
    """添加提醒：当天早上 09:00 提醒（以及提前1天早上 09:00 提醒）"""
    for trig, msg in [
        (timedelta(hours=9), f"{icon} 今天是{text}！"),
        (timedelta(days=-1, hours=9), f"{icon} 明天是{text}！"),
    ]:
        a = Alarm()
        a.add("action", "DISPLAY")
        a.add("description", msg)
        a.add("trigger", trig)
        event.add_component(a)


@dataclass(frozen=True)
class Reminder:
    name: str                    # 人名或事件名
    label: str                   # "生日" / "纪念日" / "忌日" 等
    base_date: date              # 公历出生日期 / 纪念日期
    lunar: bool = False          # True：按农历每年提醒；False：按公历
    emoji: str | None = None     # 不填则按 label 取默认值

    def __post_init__(self):
        if not self.lunar and (self.base_date.month, self.base_date.day) == (2, 29):
            raise ValueError(
                f"{self.name}：公历 2 月 29 日无法每年重复，请改用 lunar=True，"
                "或把日期改成 2 月 28 日 / 3 月 1 日"
            )

    @property
    def icon(self) -> str:
        return self.emoji or DEFAULT_EMOJI.get(self.label, "📅")

    @property
    def uid_key(self) -> str:
        return f"{self.label}-{self.name}-{'lunar' if self.lunar else 'solar'}"

    @property
    def base_note(self) -> str:
        label = "公历出生日期" if self.label == "生日" else "起始公历日期"
        return f"{label}：{self.base_date}"

    def to_event(self, this_year: int, years_count: int) -> Event:
        b = self.base_date
        ev = Event()
        ev.add("uid", f"{uuid.uuid5(uuid.NAMESPACE_URL, self.uid_key)}@reminders")
        ev.add("summary", f"{self.icon} {self.name}{self.label}")
        ev.add("dtstamp", datetime.now(timezone.utc))

        if self.lunar:
            lm, ld, text = solar_to_lunar_md(b)
            years = range(this_year, this_year + years_count + 1)
            dates = [d for y in years
                     if (d := get_solar_date_for_lunar_year(y, lm, ld))]
            first = dates[0]
            ev.add("rdate", dates[1:])      # 同一系列里列出各年日期
            desc = "\n".join([
                f"{self.name}的农历{self.label}（{text}）",
                self.base_note,
                f"提醒覆盖：{dates[0].year}–{dates[-1].year}",
            ])
            print(f"[{self.name}] 农历{text}: {dates[:3]} ...")
        else:
            first = date(this_year, b.month, b.day)
            ev.add("rrule", {"freq": "yearly"})   # 无限期每年重复
            desc = "\n".join([
                f"{self.name}的{self.label}",
                f"公历日期：{b.month}月{b.day}日（每年）",
                self.base_note,
            ])

        ev.add("description", desc)
        ev.add("dtstart", first)
        ev.add("dtend", first + timedelta(days=1))
        add_alarms(ev, self.icon, f"{self.name}{self.label}")
        return ev


def generate_ics(
    reminders: list[Reminder],
    years_count: int = 30,
    output_file: str = "reminders.ics",
) -> None:
    cal = Calendar()
    cal.add("prodid", "-//Reminder Generator//CN")
    cal.add("version", "2.0")
    cal.add("X-WR-CALNAME", "农历、公历生日/纪念日")

    this_year = date.today().year
    for r in reminders:
        cal.add_component(r.to_event(this_year, years_count))

    with open(output_file, "wb") as f:
        f.write(cal.to_ical())

    print(f"✅ 已生成：{output_file}")


if __name__ == "__main__":
    REMINDERS = [
        Reminder("外婆", "生日", date(1933, 1, 26), lunar=True),
        Reminder("老爸", "生日", date(1949, 4, 6), lunar=True),
        Reminder("老妈", "生日", date(1951, 11, 26), lunar=True),
        Reminder("老姐", "生日", date(1978, 2, 19)),
        Reminder("肖颖", "生日", date(1984, 5, 14)),
        Reminder("儿子", "生日", date(2015, 5, 19)),
        Reminder("女儿", "生日", date(2020, 4, 30)),
        Reminder("结婚", "纪念日", date(2010, 9, 12)),
        Reminder("第一次见肖颖", "纪念日", date(2009, 5, 10), emoji="💕"),
    ]
    generate_ics(REMINDERS)
