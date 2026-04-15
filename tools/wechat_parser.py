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
from collections import defaultdict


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

    # 时间习惯分析
    time_patterns = analyze_time_patterns(messages, target_name)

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
            'time_patterns': time_patterns,
        },
        'sample_messages': [m['content'] for m in target_msgs[:50] if m.get('content')],
    }


def analyze_time_patterns(messages: list, target_name: str) -> dict:
    """分析时间习惯
    
    分析内容：
    - 活跃时段：一天中哪些小时最活跃
    - 回复速度：平均回复间隔
    - 主动程度：主动发起对话的比例
    """
    # 解析时间戳
    parsed_msgs = []
    for msg in messages:
        ts_str = msg.get('timestamp', '')
        if not ts_str:
            continue
        dt = parse_timestamp(ts_str)
        if dt:
            parsed_msgs.append({
                'datetime': dt,
                'sender': msg.get('sender', ''),
                'is_target': target_name in msg.get('sender', '')
            })
    
    if not parsed_msgs:
        return {
            'peak_hours': [],
            'active_period': '未知',
            'avg_reply_minutes': None,
            'reply_speed': '未知',
            'initiation_rate': 0,
            'conversation_style': '未知'
        }
    
    # 按时间排序
    parsed_msgs.sort(key=lambda x: x['datetime'])
    
    # 分析活跃时段
    hour_counts = defaultdict(int)
    for msg in parsed_msgs:
        if msg['is_target']:
            hour_counts[msg['datetime'].hour] += 1
    
    # 找出最活跃的3个小时
    peak_hours = sorted(hour_counts.items(), key=lambda x: -x[1])[:3]
    peak_hours = [h[0] for h in sorted(peak_hours, key=lambda x: x[0])]
    
    # 判断活跃时段类型
    active_period = determine_active_period(hour_counts)
    
    # 分析回复速度
    reply_stats = calculate_reply_speed(parsed_msgs, target_name)
    
    # 分析主动程度
    initiation_stats = calculate_initiation_rate(parsed_msgs, target_name)
    
    return {
        'peak_hours': peak_hours,
        'active_period': active_period,
        'avg_reply_minutes': reply_stats['avg_minutes'],
        'reply_speed': reply_stats['speed_label'],
        'initiation_rate': initiation_stats['rate'],
        'conversation_style': initiation_stats['style']
    }


def parse_timestamp(ts_str: str) -> Optional[datetime]:
    """解析时间戳字符串"""
    formats = [
        '%Y-%m-%d %H:%M:%S',
        '%Y-%m-%d %H:%M',
        '%Y/%m/%d %H:%M:%S',
        '%Y/%m/%d %H:%M'
    ]
    for fmt in formats:
        try:
            return datetime.strptime(ts_str, fmt)
        except ValueError:
            continue
    return None


def determine_active_period(hour_counts: dict) -> str:
    """判断活跃时段类型"""
    if not hour_counts:
        return '未知'
    
    # 定义时段
    periods = {
        '清晨': (5, 8),
        '上午': (8, 12),
        '中午': (12, 14),
        '下午': (14, 18),
        '晚上': (18, 23),
        '深夜': (23, 5)  # 跨天
    }
    
    period_counts = defaultdict(int)
    for hour, count in hour_counts.items():
        for period, (start, end) in periods.items():
            if period == '深夜':
                if hour >= 23 or hour < 5:
                    period_counts[period] += count
            else:
                if start <= hour < end:
                    period_counts[period] += count
    
    if not period_counts:
        return '未知'
    
    # 找出最活跃的时段
    max_period = max(period_counts.items(), key=lambda x: x[1])
    total = sum(period_counts.values())
    
    # 如果某个时段占比超过50%，认为是该时段活跃
    if max_period[1] / total > 0.5:
        return f"{max_period[0]}活跃型"
    
    # 检查是否深夜活跃
    if period_counts.get('深夜', 0) / total > 0.3:
        return "夜猫子型"
    
    return "全天候型"


def calculate_reply_speed(parsed_msgs: list, target_name: str) -> dict:
    """计算回复速度"""
    reply_intervals = []
    
    for i in range(1, len(parsed_msgs)):
        prev_msg = parsed_msgs[i-1]
        curr_msg = parsed_msgs[i]
        
        # 只计算目标用户回复别人的间隔
        if curr_msg['is_target'] and not prev_msg['is_target']:
            interval = (curr_msg['datetime'] - prev_msg['datetime']).total_seconds() / 60
            # 过滤掉超过2小时的（可能是不同对话）
            if 0 < interval <= 120:
                reply_intervals.append(interval)
    
    if not reply_intervals:
        return {'avg_minutes': None, 'speed_label': '未知'}
    
    avg_minutes = sum(reply_intervals) / len(reply_intervals)
    
    # 判断回复速度等级
    if avg_minutes < 2:
        speed_label = '秒回型'
    elif avg_minutes < 10:
        speed_label = '快速回复'
    elif avg_minutes < 30:
        speed_label = '正常速度'
    elif avg_minutes < 60:
        speed_label = '慢回复'
    else:
        speed_label = '轮回型'
    
    return {'avg_minutes': round(avg_minutes, 1), 'speed_label': speed_label}


def calculate_initiation_rate(parsed_msgs: list, target_name: str) -> dict:
    """计算主动发起对话的比例"""
    if not parsed_msgs:
        return {'rate': 0, 'style': '未知'}
    
    # 按天分组，找出每天的第一条消息
    daily_first_msgs = defaultdict(list)
    
    for msg in parsed_msgs:
        day = msg['datetime'].strftime('%Y-%m-%d')
        daily_first_msgs[day].append(msg)
    
    # 统计每天是谁先开口
    target_initiated = 0
    total_days = len(daily_first_msgs)
    
    for day, msgs in daily_first_msgs.items():
        if msgs:
            first_msg = min(msgs, key=lambda x: x['datetime'])
            if first_msg['is_target']:
                target_initiated += 1
    
    if total_days == 0:
        return {'rate': 0, 'style': '未知'}
    
    rate = target_initiated / total_days
    
    # 判断对话风格
    if rate >= 0.6:
        style = '主动型（经常先开口）'
    elif rate >= 0.4:
        style = '平衡型（有来有往）'
    elif rate >= 0.2:
        style = '被动型（较少先开口）'
    else:
        style = '等待型（基本等别人找）'
    
    return {'rate': round(rate, 2), 'style': style}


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

        # 时间习惯分析
        time_patterns = analysis.get('time_patterns', {})
        if time_patterns:
            f.write("## 时间习惯分析\n")
            
            # 活跃时段
            peak_hours = time_patterns.get('peak_hours', [])
            if peak_hours:
                hours_str = '、'.join([f"{h}:00" for h in peak_hours])
                f.write(f"- 最活跃时段：{hours_str}\n")
            
            active_period = time_patterns.get('active_period', '未知')
            f.write(f"- 活跃类型：{active_period}\n")
            
            # 回复速度
            reply_speed = time_patterns.get('reply_speed', '未知')
            avg_reply = time_patterns.get('avg_reply_minutes')
            if avg_reply is not None:
                f.write(f"- 回复速度：{reply_speed}（平均 {avg_reply} 分钟）\n")
            else:
                f.write(f"- 回复速度：{reply_speed}\n")
            
            # 主动程度
            conversation_style = time_patterns.get('conversation_style', '未知')
            initiation_rate = time_patterns.get('initiation_rate', 0)
            f.write(f"- 对话风格：{conversation_style}（主动发起率 {int(initiation_rate * 100)}%）\n")
            
            f.write("\n")

        if result.get('sample_messages'):
            f.write("## 消息样本（前50条）\n")
            for i, msg in enumerate(result['sample_messages'], 1):
                f.write(f"{i}. {msg}\n")

    print(f"分析完成，结果已写入 {args.output}")


if __name__ == '__main__':
    main()
