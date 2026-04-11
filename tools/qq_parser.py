#!/usr/bin/env python3
"""QQ 聊天记录解析器

支持格式：
- QQ 消息管理器导出的 txt 格式
- QQ 消息管理器导出的 mht 格式

Usage:
    python3 qq_parser.py --file <path> --target <name> --output <output_path>
"""

import argparse
import re
import os
import sys
from pathlib import Path

from chat_parser_common import analyze_messages, write_analysis_report


def parse_qq_txt(file_path: str, target_name: str) -> dict:
    """解析 QQ 导出的 txt 格式

    典型格式：
    消息记录（此消息记录为文本格式，不包含图片等多媒体消息）

    消息分组:我的好友
    ================================================================
    消息对象:张三
    ================================================================

    2024-01-15 20:30:45 张三(123456)
    今天好累

    2024-01-15 20:31:02 我(654321)
    怎么了
    """
    messages = []
    current_msg = None

    # QQ 时间戳 + 发送者模式
    msg_pattern = re.compile(r'^(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})\s+(.+?)(?:\((\d+)\))?\s*$')

    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
        for line in f:
            line = line.rstrip('\n')
            match = msg_pattern.match(line)
            if match:
                if current_msg:
                    messages.append(current_msg)
                timestamp, sender, qq_number = match.groups()
                current_msg = {
                    'timestamp': timestamp,
                    'sender': sender.strip(),
                    'content': ''
                }
            elif current_msg and line.strip() and not line.startswith('==='):
                if current_msg['content']:
                    current_msg['content'] += '\n'
                current_msg['content'] += line

    if current_msg:
        messages.append(current_msg)

    return analyze_messages(messages, target_name)


def parse_qq_mht(file_path: str, target_name: str) -> dict:
    """解析 QQ 导出的 mht 格式（HTML 内容）"""
    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
        content = f.read()

    # 去除 HTML 标签
    clean_text = re.sub(r'<[^>]+>', '\n', content)
    clean_text = re.sub(r'\n{3,}', '\n\n', clean_text)

    return {
        'target_name': target_name,
        'format': 'mht',
        'total_messages': 0,
        'target_messages': 0,
        'analysis': {
            'note': 'MHT 格式，已提取纯文本'
        },
        'sample_messages': [],
        'raw_text': clean_text[:20000],
    }


def main():
    parser = argparse.ArgumentParser(description='QQ 聊天记录解析器')
    parser.add_argument('--file', required=True, help='输入文件路径')
    parser.add_argument('--target', required=True, help='目标对象的名字/昵称（如"我"）')
    parser.add_argument('--output', required=True, help='输出文件路径')

    args = parser.parse_args()

    if not os.path.exists(args.file):
        print(f"错误：文件不存在 {args.file}", file=sys.stderr)
        sys.exit(1)

    ext = Path(args.file).suffix.lower()
    if ext == '.mht' or ext == '.mhtml':
        result = parse_qq_mht(args.file, args.target)
    else:
        result = parse_qq_txt(args.file, args.target)

    # 输出分析结果
    source_info = {
        'file': args.file,
        'format': 'mht' if ext in ['.mht', '.mhtml'] else 'txt',
    }
    write_analysis_report(args.output, "QQ 聊天记录分析", source_info, result, include_raw=(ext in ['.mht', '.mhtml']))

    print(f"分析完成，结果已写入 {args.output}")


if __name__ == '__main__':
    main()
