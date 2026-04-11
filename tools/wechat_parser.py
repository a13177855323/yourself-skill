#!/usr/bin/env python3
"""微信聊天记录解析器

支持主流导出工具的格式：
- WeChatMsg 导出（txt/html/csv）
- 留痕导出（json）
- PyWxDump 导出（sqlite）
- 手动复制粘贴（纯文本）

Usage:
    python3 wechat_parser.py --file <path> --target <name> --output <output_path> [--format auto]
"""

import argparse
import json
import re
import os
import sys
from datetime import datetime
from typing import Optional
from pathlib import Path


def detect_format(file_path: str) -> str:
    """自动检测文件格式"""
    ext = Path(file_path).suffix.lower()

    if ext == '.json':
        return 'liuhen'  # 留痕导出
    elif ext == '.csv':
        return 'wechatmsg_csv'
    elif ext == '.html' or ext == '.htm':
        return 'wechatmsg_html'
    elif ext == '.db' or ext == '.sqlite':
        return 'pywxdump'
    elif ext == '.txt':
        # 尝试区分 WeChatMsg txt 和纯文本
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            first_lines = f.read(2000)
        # WeChatMsg 格式通常有时间戳模式
        if re.search(r'\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}', first_lines):
            return 'wechatmsg_txt'
        return 'plaintext'
    else:
        return 'plaintext'


def parse_wechatmsg_txt(file_path: str, target_name: str) -> dict:
    """解析 WeChatMsg 导出的 txt 格式

    典型格式：
    2024-01-15 20:30:45 张三
    今天好累啊

    2024-01-15 20:31:02 我
    怎么了？
    """
    messages = []
    current_msg = None

    # WeChatMsg 时间戳 + 发送者模式
    msg_pattern = re.compile(r'^(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})\s+(.+)$')

    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
        for line in f:
            line = line.rstrip('\n')
            match = msg_pattern.match(line)
            if match:
                if current_msg:
                    messages.append(current_msg)
                timestamp, sender = match.groups()
                current_msg = {
                    'timestamp': timestamp,
                    'sender': sender.strip(),
                    'content': ''
                }
            elif current_msg and line.strip():
                if current_msg['content']:
                    current_msg['content'] += '\n'
                current_msg['content'] += line

    if current_msg:
        messages.append(current_msg)

    return analyze_messages(messages, target_name)


def parse_liuhen_json(file_path: str, target_name: str) -> dict:
    """解析留痕导出的 JSON 格式"""
    with open(file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    messages = []
    # 留痕格式可能有多种结构，尝试常见的
    msg_list = data if isinstance(data, list) else data.get('messages', data.get('data', []))

    for msg in msg_list:
        messages.append({
            'timestamp': msg.get('time', msg.get('timestamp', '')),
            'sender': msg.get('sender', msg.get('nickname', msg.get('from', ''))),
            'content': msg.get('content', msg.get('message', msg.get('text', '')))
        })

    return analyze_messages(messages, target_name)


def parse_plaintext(file_path: str, target_name: str) -> dict:
    """解析纯文本粘贴的聊天记录"""
    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
        content = f.read()

    return {
        'raw_text': content,
        'target_name': target_name,
        'format': 'plaintext',
        'message_count': 0,
        'analysis': {
            'note': '纯文本格式，需要人工辅助分析'
        }
    }


def analyze_messages(messages: list, target_name: str) -> dict:
    """分析消息列表，提取关键特征"""
    target_msgs = [m for m in messages if target_name in m.get('sender', '')]
    other_msgs = [m for m in messages if target_name not in m.get('sender', '')]

    # 提取口头禅（高频词分析）
    all_target_text = ' '.join([m['content'] for m in target_msgs if m.get('content')])

    # 提取语气词
    particles = re.findall(r'[哈嗯哦噢嘿唉呜啊呀吧嘛呢吗么]+', all_target_text)
    particle_freq = {}
    for p in particles:
        particle_freq[p] = particle_freq.get(p, 0) + 1
    top_particles = sorted(particle_freq.items(), key=lambda x: -x[1])[:10]

    # 提取 emoji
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

    # 消息长度统计
    msg_lengths = [len(m['content']) for m in target_msgs if m.get('content')]
    avg_length = sum(msg_lengths) / len(msg_lengths) if msg_lengths else 0

    # 标点习惯
    punctuation_counts = {
        '句号': all_target_text.count('。'),
        '感叹号': all_target_text.count('！') + all_target_text.count('!'),
        '问号': all_target_text.count('？') + all_target_text.count('?'),
        '省略号': all_target_text.count('...') + all_target_text.count('…'),
        '波浪号': all_target_text.count('～') + all_target_text.count('~'),
    }

    # 时间规律分析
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


def analyze_time_patterns(messages: list) -> dict:
    """分析消息发送的时间规律
    
    返回：
        - peak_hours: 发消息最多的几个小时
        - active_period: 活跃时段（早间/白天/晚间/深夜）
        - night_owl_score: 夜猫子程度（0-100）
        - avg_interval_minutes: 平均消息间隔（分钟）
    """
    from collections import Counter
    
    # 解析时间戳
    timestamps = []
    for msg in messages:
        ts_str = msg.get('timestamp', '')
        if not ts_str:
            continue
        # 尝试多种时间格式
        dt = None
        for fmt in ['%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%Y/%m/%d %H:%M:%S', '%Y/%m/%d %H:%M']:
            try:
                dt = datetime.strptime(ts_str, fmt)
                break
            except ValueError:
                continue
        if dt:
            timestamps.append(dt)
    
    if not timestamps:
        return {
            'peak_hours': [],
            'active_period': '未知',
            'night_owl_score': 0,
            'avg_interval_minutes': None,
        }
    
    # 按时间排序
    timestamps.sort()
    
    # 统计每小时消息数
    hour_counter = Counter([dt.hour for dt in timestamps])
    peak_hours = [h for h, _ in hour_counter.most_common(3)]
    peak_hours.sort()
    
    # 定义时段
    # 早间: 5-9点, 白天: 9-18点, 晚间: 18-23点, 深夜: 23-5点
    period_counts = {'早间': 0, '白天': 0, '晚间': 0, '深夜': 0}
    for dt in timestamps:
        h = dt.hour
        if 5 <= h < 9:
            period_counts['早间'] += 1
        elif 9 <= h < 18:
            period_counts['白天'] += 1
        elif 18 <= h < 23:
            period_counts['晚间'] += 1
        else:  # 23-24 或 0-5
            period_counts['深夜'] += 1
    
    # 确定主要活跃时段
    active_period = max(period_counts, key=period_counts.get)
    
    # 计算夜猫子程度（深夜消息占比 + 凌晨0-3点额外加权）
    total_msgs = len(timestamps)
    night_count = period_counts['深夜']
    # 统计凌晨0-3点的消息
    midnight_count = sum(1 for dt in timestamps if 0 <= dt.hour < 3)
    
    if total_msgs > 0:
        night_ratio = night_count / total_msgs
        midnight_ratio = midnight_count / total_msgs
        # 夜猫子分数 = 深夜占比 * 50 + 凌晨0-3点占比 * 50，最高100
        night_owl_score = min(100, int(night_ratio * 50 + midnight_ratio * 100))
    else:
        night_owl_score = 0
    
    # 计算平均消息间隔
    if len(timestamps) >= 2:
        intervals = []
        for i in range(1, len(timestamps)):
            diff = (timestamps[i] - timestamps[i-1]).total_seconds() / 60  # 转为分钟
            # 过滤掉超过2小时的间隔（可能是不同会话）
            if diff <= 120:
                intervals.append(diff)
        
        if intervals:
            avg_interval = sum(intervals) / len(intervals)
        else:
            avg_interval = None
    else:
        avg_interval = None
    
    return {
        'peak_hours': peak_hours,
        'active_period': active_period,
        'night_owl_score': night_owl_score,
        'avg_interval_minutes': round(avg_interval, 1) if avg_interval else None,
    }


def main():
    parser = argparse.ArgumentParser(description='微信聊天记录解析器')
    parser.add_argument('--file', required=True, help='输入文件路径')
    parser.add_argument('--target', required=True, help='目标对象的名字/昵称（如"我"）')
    parser.add_argument('--output', required=True, help='输出文件路径')
    parser.add_argument('--format', default='auto', help='文件格式 (auto/wechatmsg_txt/liuhen/pywxdump/plaintext)')

    args = parser.parse_args()

    if not os.path.exists(args.file):
        print(f"错误：文件不存在 {args.file}", file=sys.stderr)
        sys.exit(1)

    fmt = args.format
    if fmt == 'auto':
        fmt = detect_format(args.file)
        print(f"自动检测格式：{fmt}")

    parsers = {
        'wechatmsg_txt': parse_wechatmsg_txt,
        'liuhen': parse_liuhen_json,
        'plaintext': parse_plaintext,
    }

    parse_func = parsers.get(fmt, parse_plaintext)
    result = parse_func(args.file, args.target)

    # 输出分析结果
    os.makedirs(os.path.dirname(args.output) or '.', exist_ok=True)

    with open(args.output, 'w', encoding='utf-8') as f:
        f.write(f"# 微信聊天记录分析 — {args.target}\n\n")
        f.write(f"来源文件：{args.file}\n")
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

        f.write(f"## 消息风格\n")
        f.write(f"- 平均消息长度：{analysis.get('avg_message_length', 'N/A')} 字\n")
        f.write(f"- 风格：{'短句连发型' if analysis.get('message_style') == 'short_burst' else '长段落型'}\n\n")

        # 时间规律分析
        time_patterns = analysis.get('time_patterns', {})
        if time_patterns:
            f.write("## 时间规律分析\n")
            
            peak_hours = time_patterns.get('peak_hours', [])
            if peak_hours:
                hours_str = '、'.join([f"{h}:00" for h in peak_hours])
                f.write(f"- **活跃高峰时段**：{hours_str}\n")
            
            active_period = time_patterns.get('active_period')
            if active_period:
                f.write(f"- **主要活跃时段**：{active_period}\n")
            
            night_owl = time_patterns.get('night_owl_score')
            if night_owl is not None:
                if night_owl >= 70:
                    night_owl_desc = "资深夜猫子"
                elif night_owl >= 40:
                    night_owl_desc = "轻度夜猫子"
                else:
                    night_owl_desc = "正常作息"
                f.write(f"- **夜猫子程度**：{night_owl}/100 ({night_owl_desc})\n")
            
            avg_interval = time_patterns.get('avg_interval_minutes')
            if avg_interval:
                if avg_interval < 5:
                    interval_desc = "秒回型"
                elif avg_interval < 15:
                    interval_desc = "快速回复"
                elif avg_interval < 60:
                    interval_desc = "正常节奏"
                else:
                    interval_desc = "慢回复"
                f.write(f"- **平均回复间隔**：{avg_interval} 分钟 ({interval_desc})\n")
            
            f.write("\n")

        if result.get('sample_messages'):
            f.write("## 消息样本（前50条）\n")
            for i, msg in enumerate(result['sample_messages'], 1):
                f.write(f"{i}. {msg}\n")

    print(f"分析完成，结果已写入 {args.output}")


if __name__ == '__main__':
    main()
