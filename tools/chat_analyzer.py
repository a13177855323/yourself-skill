#!/usr/bin/env python3
"""通用聊天分析工具

微信/QQ 聊天记录解析器的共享分析逻辑：
- 语气词、emoji、标点习惯分析
- 消息长度、消息风格判断
- 时间规律、夜猫子程度分析
"""

import re
from datetime import datetime


def analyze_messages(messages: list, target_name: str) -> dict:
    """分析消息列表，提取关键特征（微信/QQ 通用）"""
    target_msgs = [m for m in messages if target_name in m.get('sender', '')]
    other_msgs = [m for m in messages if target_name not in m.get('sender', '')]

    all_target_text = ' '.join([m['content'] for m in target_msgs if m.get('content')])

    particles = re.findall(r'[哈嗯哦噢嘿唉呜啊呀吧嘛呢吗么]+', all_target_text)
    particle_freq = {}
    for p in particles:
        particle_freq[p] = particle_freq.get(p, 0) + 1
    top_particles = sorted(particle_freq.items(), key=lambda x: -x[1])[:10]

    emoji_pattern = re.compile(
        r'[\U0001F600-\U0001F64F\U0001F300-\U0001F5FF'
        r'\U0001F680-\U0001F6FF\U0001F1E0-\U0001F1FF'
        r'\U00002702-\U000027B0\U0000FE00-\U0000FE0F'
        r'\U0001F900-\U0001F9FF]+', re.UNICODE
    )
    emojis = emoji_pattern.findall(all_target_text)
    emoji_freq = {}
    for e in emojis:
        emoji_freq[e] = emoji_freq.get(e, 0) + 1
    top_emojis = sorted(emoji_freq.items(), key=lambda x: -x[1])[:10]

    msg_lengths = [len(m['content']) for m in target_msgs if m.get('content')]
    avg_length = sum(msg_lengths) / len(msg_lengths) if msg_lengths else 0

    punctuation_counts = {
        '句号': all_target_text.count('。'),
        '感叹号': all_target_text.count('！') + all_target_text.count('!'),
        '问号': all_target_text.count('？') + all_target_text.count('?'),
        '省略号': all_target_text.count('...') + all_target_text.count('…'),
        '波浪号': all_target_text.count('～') + all_target_text.count('~'),
    }

    time_analysis = {}
    target_times = []
    for m in target_msgs:
        ts = m.get('timestamp', '')
        if ts:
            try:
                for fmt in ['%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%Y/%m/%d %H:%M:%S']:
                    try:
                        dt = datetime.strptime(ts[:19], fmt)
                        target_times.append(dt)
                        break
                    except ValueError:
                        continue
            except:
                pass

    if target_times:
        hour_counts = {}
        for dt in target_times:
            hour = dt.hour
            hour_counts[hour] = hour_counts.get(hour, 0) + 1

        top_hours = sorted(hour_counts.items(), key=lambda x: -x[1])[:5]

        period_counts = {
            '早间 (6-9点)': sum(hour_counts.get(h, 0) for h in range(6, 10)),
            '白天 (10-17点)': sum(hour_counts.get(h, 0) for h in range(10, 18)),
            '晚间 (18-23点)': sum(hour_counts.get(h, 0) for h in range(18, 24)),
            '深夜 (0-5点)': sum(hour_counts.get(h, 0) for h in range(0, 6)),
        }
        active_period = max(period_counts.items(), key=lambda x: x[1])[0]

        night_owl_ratio = period_counts['深夜 (0-5点)'] / len(target_times) * 100
        if night_owl_ratio >= 30:
            night_owl_level = '重度夜猫子'
        elif night_owl_ratio >= 15:
            night_owl_level = '中度夜猫子'
        elif night_owl_ratio >= 5:
            night_owl_level = '轻度夜猫子'
        else:
            night_owl_level = '作息规律'

        sorted_times = sorted(target_times)
        intervals = []
        for i in range(1, len(sorted_times)):
            delta = sorted_times[i] - sorted_times[i-1]
            if delta.total_seconds() < 86400:
                intervals.append(delta.total_seconds() / 60)
        avg_interval_minutes = sum(intervals) / len(intervals) if intervals else 0

        time_analysis = {
            'top_active_hours': top_hours,
            'period_distribution': period_counts,
            'active_period': active_period,
            'night_owl_level': night_owl_level,
            'night_owl_ratio': round(night_owl_ratio, 1),
            'avg_interval_minutes': round(avg_interval_minutes, 1),
        }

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
            'time_pattern': time_analysis,
        },
        'sample_messages': [m['content'] for m in target_msgs[:50] if m.get('content')],
    }


def write_analysis_report(output_path: str, title: str, source_file: str,
                          fmt: str, result: dict) -> None:
    """写入标准化的聊天分析报告（微信/QQ 通用输出格式）"""
    import os
    os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(f"{title}\n\n")
        if source_file:
            f.write(f"来源文件：{source_file}\n")
        if fmt:
            f.write(f"检测格式：{fmt}\n")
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

        if analysis:
            f.write("## 消息风格\n")
            f.write(f"- 平均消息长度：{analysis.get('avg_message_length', 'N/A')} 字\n")
            f.write(f"- 风格：{'短句连发型' if analysis.get('message_style') == 'short_burst' else '长段落型'}\n\n")

        time_pattern = analysis.get('time_pattern', {})
        if time_pattern:
            f.write("## 发消息时间规律\n")

            if time_pattern.get('top_active_hours'):
                f.write("### 最活跃时段（Top 5）\n")
                for hour, count in time_pattern['top_active_hours']:
                    f.write(f"- {hour:02d}:00 ~ {hour:02d}:59 — {count}条消息\n")
                f.write("\n")

            if time_pattern.get('period_distribution'):
                f.write("### 时段分布\n")
                for period, count in time_pattern['period_distribution'].items():
                    f.write(f"- {period}: {count}条消息\n")
                f.write(f"\n- **主要活跃时段**：{time_pattern.get('active_period', 'N/A')}\n")
                f.write(f"- **夜猫子程度**：{time_pattern.get('night_owl_level', 'N/A')}（深夜消息占比 {time_pattern.get('night_owl_ratio', 0)}%）\n")
                f.write(f"- **平均消息间隔**：{time_pattern.get('avg_interval_minutes', 'N/A')} 分钟\n\n")

        if result.get('sample_messages'):
            f.write("## 消息样本（前50条）\n")
            for i, msg in enumerate(result['sample_messages'], 1):
                f.write(f"{i}. {msg}\n")
        elif result.get('raw_text'):
            f.write("## 原始文本（截取）\n\n")
            f.write(result['raw_text'][:10000])
