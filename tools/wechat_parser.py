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
from typing import Dict, List, Tuple, Optional
from pathlib import Path


EMOJI_PATTERN = re.compile(
    r'[\U0001F600-\U0001F64F\U0001F300-\U0001F5FF'
    r'\U0001F680-\U0001F6FF\U0001F1E0-\U0001F1FF'
    r'\U00002702-\U000027B0\U0000FE00-\U0000FE0F'
    r'\U0001F900-\U0001F9FF]+', re.UNICODE
)


def detect_format(file_path: str) -> str:
    """自动检测文件格式"""
    ext = Path(file_path).suffix.lower()

    if ext == '.json':
        return 'liuhen'
    elif ext == '.csv':
        return 'wechatmsg_csv'
    elif ext == '.html' or ext == '.htm':
        return 'wechatmsg_html'
    elif ext == '.db' or ext == '.sqlite':
        return 'pywxdump'
    elif ext == '.txt':
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            first_lines = f.read(2000)
        if re.search(r'\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}', first_lines):
            return 'wechatmsg_txt'
        return 'plaintext'
    else:
        return 'plaintext'


def parse_wechatmsg_txt(file_path: str, target_name: str) -> dict:
    """解析 WeChatMsg 导出的 txt 格式"""
    messages = []
    current_msg = None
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


def filter_messages(messages: List[Dict], target_name: str) -> Tuple[List[Dict], List[Dict]]:
    """过滤出目标消息和其他消息"""
    target_msgs = [m for m in messages if target_name in m.get('sender', '')]
    other_msgs = [m for m in messages if target_name not in m.get('sender', '')]
    return target_msgs, other_msgs


def extract_particles(text: str) -> List[Tuple[str, int]]:
    """提取语气词并统计频率"""
    particles = re.findall(r'[哈嗯哦噢嘿唉呜啊呀吧嘛呢吗么]+', text)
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


def calculate_avg_length(messages: List[Dict]) -> float:
    """计算消息平均长度"""
    lengths = [len(m['content']) for m in messages if m.get('content')]
    return sum(lengths) / len(lengths) if lengths else 0


def analyze_messages(messages: List[Dict], target_name: str) -> Dict:
    """分析消息列表，提取关键特征"""
    target_msgs, other_msgs = filter_messages(messages, target_name)
    all_target_text = ' '.join([m['content'] for m in target_msgs if m.get('content')])

    avg_length = calculate_avg_length(target_msgs)

    return {
        'target_name': target_name,
        'total_messages': len(messages),
        'target_messages': len(target_msgs),
        'other_messages': len(other_msgs),
        'analysis': {
            'top_particles': extract_particles(all_target_text),
            'top_emojis': extract_emojis(all_target_text),
            'avg_message_length': round(avg_length, 1),
            'punctuation_habits': count_punctuation(all_target_text),
            'message_style': 'short_burst' if avg_length < 20 else 'long_form',
        },
        'sample_messages': [m['content'] for m in target_msgs[:50] if m.get('content')],
    }


def write_header(f, target_name: str, source_file: str, fmt: str, result: Dict) -> None:
    """写入报告头部信息"""
    f.write(f"# 微信聊天记录分析 — {target_name}\n\n")
    f.write(f"来源文件：{source_file}\n")
    f.write(f"检测格式：{fmt}\n")
    f.write(f"总消息数：{result.get('total_messages', 'N/A')}\n")
    f.write(f"目标消息数：{result.get('target_messages', 'N/A')}\n\n")


def write_particles_section(f, particles: List[Tuple[str, int]]) -> None:
    """写入高频语气词部分"""
    if not particles:
        return
    f.write("## 高频语气词\n")
    for word, count in particles:
        f.write(f"- {word}: {count}次\n")
    f.write("\n")


def write_emojis_section(f, emojis: List[Tuple[str, int]]) -> None:
    """写入高频 Emoji 部分"""
    if not emojis:
        return
    f.write("## 高频 Emoji\n")
    for emoji, count in emojis:
        f.write(f"- {emoji}: {count}次\n")
    f.write("\n")


def write_punctuation_section(f, punctuation: Dict[str, int]) -> None:
    """写入标点习惯部分"""
    if not punctuation:
        return
    f.write("## 标点习惯\n")
    for punct, count in punctuation.items():
        f.write(f"- {punct}: {count}次\n")
    f.write("\n")


def write_style_section(f, analysis: Dict) -> None:
    """写入消息风格部分"""
    f.write("## 消息风格\n")
    f.write(f"- 平均消息长度：{analysis.get('avg_message_length', 'N/A')} 字\n")
    style = '短句连发型' if analysis.get('message_style') == 'short_burst' else '长段落型'
    f.write(f"- 风格：{style}\n\n")


def write_samples_section(f, samples: List[str]) -> None:
    """写入消息样本部分"""
    if not samples:
        return
    f.write("## 消息样本（前50条）\n")
    for i, msg in enumerate(samples, 1):
        f.write(f"{i}. {msg}\n")


def write_report(output_path: str, target_name: str, source_file: str, 
                 fmt: str, result: Dict) -> None:
    """生成分析报告"""
    os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)
    analysis = result.get('analysis', {})

    with open(output_path, 'w', encoding='utf-8') as f:
        write_header(f, target_name, source_file, fmt, result)
        write_particles_section(f, analysis.get('top_particles', []))
        write_emojis_section(f, analysis.get('top_emojis', []))
        write_punctuation_section(f, analysis.get('punctuation_habits', {}))
        write_style_section(f, analysis)
        write_samples_section(f, result.get('sample_messages', []))


def get_parser(format_hint: str) -> callable:
    """获取对应格式的解析器函数"""
    parsers = {
        'wechatmsg_txt': parse_wechatmsg_txt,
        'liuhen': parse_liuhen_json,
        'plaintext': parse_plaintext,
    }
    return parsers.get(format_hint, parse_plaintext)


def parse_arguments() -> argparse.Namespace:
    """解析命令行参数"""
    parser = argparse.ArgumentParser(description='微信聊天记录解析器')
    parser.add_argument('--file', required=True, help='输入文件路径')
    parser.add_argument('--target', required=True, help='目标对象的名字/昵称（如"我"）')
    parser.add_argument('--output', required=True, help='输出文件路径')
    parser.add_argument('--format', default='auto', help='文件格式 (auto/wechatmsg_txt/liuhen/pywxdump/plaintext)')
    return parser.parse_args()


def main():
    """主函数"""
    args = parse_arguments()

    if not os.path.exists(args.file):
        print(f"错误：文件不存在 {args.file}", file=sys.stderr)
        sys.exit(1)

    fmt = args.format
    if fmt == 'auto':
        fmt = detect_format(args.file)
        print(f"自动检测格式：{fmt}")

    parser_func = get_parser(fmt)
    result = parser_func(args.file, args.target)

    write_report(args.output, args.target, args.file, fmt, result)
    print(f"分析完成，结果已写入 {args.output}")


if __name__ == '__main__':
    main()
