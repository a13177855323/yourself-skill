#!/usr/bin/env python3
"""聊天记录分析公共模块

提供消息分析和报告生成的通用功能，供 wechat_parser.py 和 qq_parser.py 使用。
"""

import re
from datetime import datetime
from typing import Dict, List, Tuple, Optional


EMOJI_PATTERN = re.compile(
    r'[\U0001F600-\U0001F64F\U0001F300-\U0001F5FF'
    r'\U0001F680-\U0001F6FF\U0001F1E0-\U0001F1FF'
    r'\U00002702-\U000027B0\U0000FE00-\U0000FE0F'
    r'\U0001F900-\U0001F9FF]+', re.UNICODE
)

PARTICLE_PATTERN = re.compile(r'[哈嗯哦噢嘿唉呜啊呀吧嘛呢吗么]+')

TIME_PATTERNS = [
    re.compile(r'^(\d{4})-(\d{2})-(\d{2})\s+(\d{2}):(\d{2}):(\d{2})'),
    re.compile(r'^(\d{4})/(\d{2})/(\d{2})\s+(\d{2}):(\d{2}):(\d{2})'),
    re.compile(r'^(\d{2}):(\d{2}):(\d{2})$'),
]


def extract_particles(text: str) -> List[Tuple[str, int]]:
    """提取语气词并统计频率"""
    particles = PARTICLE_PATTERN.findall(text)
    freq = {}
    for p in particles:
        freq[p] = freq.get(p, 0) + 1
    return sorted(freq.items(), key=lambda x: -x[1])[:10]


def extract_emojis(text: str) -> List[Tuple[str, int]]:
    """提取 Emoji 并统计频率"""
    emojis = EMOJI_PATTERN.findall(text)
    freq = {}
    for e in emojis:
        freq[e] = freq.get(e, 0) + 1
    return sorted(freq.items(), key=lambda x: -x[1])[:10]


def count_punctuation(text: str) -> Dict[str, int]:
    """统计标点符号使用频率"""
    return {
        '句号': text.count('。'),
        '感叹号': text.count('！') + text.count('!'),
        '问号': text.count('？') + text.count('?'),
        '省略号': text.count('...') + text.count('…'),
        '波浪号': text.count('～') + text.count('~'),
    }


def parse_timestamp(timestamp: str) -> Optional[datetime]:
    """解析时间戳字符串为 datetime 对象"""
    if not timestamp:
        return None

    for pattern in TIME_PATTERNS:
        match = pattern.match(timestamp.strip())
        if match:
            groups = match.groups()
            try:
                if len(groups) == 6:
                    return datetime(
                        int(groups[0]), int(groups[1]), int(groups[2]),
                        int(groups[3]), int(groups[4]), int(groups[5])
                    )
                elif len(groups) == 3:
                    return datetime(2000, 1, 1, int(groups[0]), int(groups[1]), int(groups[2]))
            except ValueError:
                pass
    return None


def analyze_time_patterns(messages: List[Dict]) -> Dict:
    """分析消息时间规律"""
    hour_counts = {}
    parsed_times = []

    for msg in messages:
        dt = parse_timestamp(msg.get('timestamp', ''))
        if dt:
            hour = dt.hour
            hour_counts[hour] = hour_counts.get(hour, 0) + 1
            parsed_times.append(dt)

    if not hour_counts:
        return {
            'note': '未能解析时间信息',
            'top_hours': [],
            'active_periods': {},
            'night_owl_level': '未知',
            'avg_interval_minutes': None,
        }

    sorted_hours = sorted(hour_counts.items(), key=lambda x: -x[1])
    top_hours = sorted_hours[:5]

    periods = {
        '早间(6-9点)': sum(hour_counts.get(h, 0) for h in range(6, 10)),
        '白天(9-18点)': sum(hour_counts.get(h, 0) for h in range(9, 18)),
        '晚间(18-23点)': sum(hour_counts.get(h, 0) for h in range(18, 23)),
        '深夜(23-6点)': sum(hour_counts.get(h, 0) for h in list(range(23, 24)) + list(range(0, 6))),
    }

    total_msgs = sum(hour_counts.values())
    late_night_msgs = periods['深夜(23-6点)']
    night_owl_ratio = late_night_msgs / total_msgs if total_msgs > 0 else 0

    if night_owl_ratio >= 0.4:
        night_owl_level = '重度夜猫子'
    elif night_owl_ratio >= 0.25:
        night_owl_level = '中度夜猫子'
    elif night_owl_ratio >= 0.15:
        night_owl_level = '轻度夜猫子'
    else:
        night_owl_level = '作息规律'

    avg_interval = None
    if len(parsed_times) >= 2:
        parsed_times.sort()
        intervals = []
        for i in range(1, len(parsed_times)):
            diff = (parsed_times[i] - parsed_times[i-1]).total_seconds() / 60
            if diff < 1440:
                intervals.append(diff)
        if intervals:
            avg_interval = round(sum(intervals) / len(intervals), 1)

    return {
        'top_hours': [(f'{h}点', count) for h, count in top_hours],
        'active_periods': periods,
        'night_owl_level': night_owl_level,
        'night_owl_ratio': round(night_owl_ratio * 100, 1),
        'avg_interval_minutes': avg_interval,
        'hour_distribution': {f'{h}点': hour_counts.get(h, 0) for h in range(24)},
    }


def analyze_messages(messages: List[Dict], target_name: str) -> Dict:
    """分析消息列表，提取关键特征"""
    target_msgs = [m for m in messages if target_name in m.get('sender', '')]
    other_msgs = [m for m in messages if target_name not in m.get('sender', '')]

    all_target_text = ' '.join([m['content'] for m in target_msgs if m.get('content')])

    top_particles = extract_particles(all_target_text)
    top_emojis = extract_emojis(all_target_text)
    punctuation_counts = count_punctuation(all_target_text)

    msg_lengths = [len(m['content']) for m in target_msgs if m.get('content')]
    avg_length = sum(msg_lengths) / len(msg_lengths) if msg_lengths else 0

    time_analysis = analyze_time_patterns(target_msgs)

    return {
        'target_name': target_name,
        'total_messages': len(messages),
        'target_messages': len(target_msgs),
        'other_messages': len(other_msgs),
        'analysis': {
            'top_particles': top_particles,
            'top_emojis': top_emojis,
            'avg_message_length': round(avg_length, 1),
            'punctuation_habits': punctuation_counts,
            'message_style': 'short_burst' if avg_length < 20 else 'long_form',
            'time_patterns': time_analysis,
        },
        'sample_messages': [m['content'] for m in target_msgs[:50] if m.get('content')],
    }


def generate_report(result: Dict, output_path: str, source_file: str, 
                    detected_format: str, platform_name: str = '聊天记录') -> None:
    """生成分析报告 Markdown 文件"""
    import os
    
    os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(f"# {platform_name}分析 — {result.get('target_name', '未知')}\n\n")
        f.write(f"来源文件：{source_file}\n")
        f.write(f"检测格式：{detected_format}\n")
        f.write(f"总消息数：{result.get('total_messages', 'N/A')}\n")
        f.write(f"目标消息数：{result.get('target_messages', 'N/A')}\n\n")

        analysis = result.get('analysis', {})

        if analysis.get('top_particles'):
            f.write("## 高频语气词\n")
            for word, count in analysis['top_particles']:
                f.write(f"- {word}: {count}次\n")
            f.write("\n")

        if analysis.get('top_emojis'):
            f.write("## 高频 Emoji\n")
            for emoji, count in analysis['top_emojis']:
                f.write(f"- {emoji}: {count}次\n")
            f.write("\n")

        if analysis.get('punctuation_habits'):
            f.write("## 标点习惯\n")
            for punct, count in analysis['punctuation_habits'].items():
                f.write(f"- {punct}: {count}次\n")
            f.write("\n")

        f.write("## 消息风格\n")
        f.write(f"- 平均消息长度：{analysis.get('avg_message_length', 'N/A')} 字\n")
        style = '短句连发型' if analysis.get('message_style') == 'short_burst' else '长段落型'
        f.write(f"- 风格：{style}\n\n")

        time_patterns = analysis.get('time_patterns', {})
        if time_patterns:
            f.write("## 时间规律分析\n\n")

            if time_patterns.get('top_hours'):
                f.write("### 发消息最多的时段\n")
                for hour, count in time_patterns['top_hours']:
                    f.write(f"- {hour}: {count}条消息\n")
                f.write("\n")

            if time_patterns.get('active_periods'):
                f.write("### 各时段活跃度\n")
                for period, count in time_patterns['active_periods'].items():
                    f.write(f"- {period}: {count}条消息\n")
                f.write("\n")

            f.write("### 作息特征\n")
            f.write(f"- 夜猫子程度：{time_patterns.get('night_owl_level', '未知')}\n")
            f.write(f"- 深夜消息占比：{time_patterns.get('night_owl_ratio', 'N/A')}%\n")
            avg_interval = time_patterns.get('avg_interval_minutes')
            if avg_interval is not None:
                f.write(f"- 平均消息间隔：{avg_interval} 分钟\n")
            else:
                f.write("- 平均消息间隔：数据不足\n")
            f.write("\n")

            if time_patterns.get('hour_distribution'):
                f.write("### 24小时分布\n")
                f.write("```\n")
                hour_dist = time_patterns['hour_distribution']
                max_count = max(hour_dist.values()) if hour_dist else 1
                for h in range(24):
                    key = f'{h}点'
                    count = hour_dist.get(key, 0)
                    bar_len = int(count / max_count * 20) if max_count > 0 else 0
                    bar = '█' * bar_len
                    f.write(f"{h:2d}点 | {bar} {count}\n")
                f.write("```\n\n")

        if result.get('sample_messages'):
            f.write("## 消息样本（前50条）\n")
            for i, msg in enumerate(result['sample_messages'], 1):
                f.write(f"{i}. {msg}\n")
