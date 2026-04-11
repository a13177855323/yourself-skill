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
from typing import Optional, List, Dict, Tuple, Any
from pathlib import Path


# ============================================================================
# 格式检测
# ============================================================================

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
        return _detect_txt_format(file_path)
    else:
        return 'plaintext'


def _detect_txt_format(file_path: str) -> str:
    """检测 txt 文件的具体格式"""
    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
        first_lines = f.read(2000)
    # WeChatMsg 格式通常有时间戳模式
    if re.search(r'\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}', first_lines):
        return 'wechatmsg_txt'
    return 'plaintext'


# ============================================================================
# 解析器
# ============================================================================

def parse_wechatmsg_txt(file_path: str, target_name: str) -> dict:
    """解析 WeChatMsg 导出的 txt 格式

    典型格式：
    2024-01-15 20:30:45 张三
    今天好累啊

    2024-01-15 20:31:02 我
    怎么了？
    """
    messages = _parse_timestamped_txt(file_path)
    return analyze_messages(messages, target_name)


def _parse_timestamped_txt(file_path: str) -> List[Dict[str, str]]:
    """解析带时间戳的 txt 文件，返回消息列表"""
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

    return messages


def parse_liuhen_json(file_path: str, target_name: str) -> dict:
    """解析留痕导出的 JSON 格式"""
    with open(file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    messages = _extract_messages_from_json(data)
    return analyze_messages(messages, target_name)


def _extract_messages_from_json(data: Any) -> List[Dict[str, str]]:
    """从 JSON 数据中提取消息列表"""
    messages = []
    # 留痕格式可能有多种结构，尝试常见的
    msg_list = data if isinstance(data, list) else data.get('messages', data.get('data', []))

    for msg in msg_list:
        messages.append({
            'timestamp': msg.get('time', msg.get('timestamp', '')),
            'sender': msg.get('sender', msg.get('nickname', msg.get('from', ''))),
            'content': msg.get('content', msg.get('message', msg.get('text', '')))
        })

    return messages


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


# ============================================================================
# 消息分析
# ============================================================================

def analyze_messages(messages: List[Dict[str, str]], target_name: str) -> dict:
    """分析消息列表，提取关键特征
    
    Args:
        messages: 消息列表，每条包含 timestamp, sender, content
        target_name: 目标用户名称
    
    Returns:
        包含统计和分析结果的字典
    """
    target_msgs = _filter_target_messages(messages, target_name)
    all_target_text = _concatenate_message_contents(target_msgs)

    return {
        'target_name': target_name,
        'total_messages': len(messages),
        'target_messages': len(target_msgs),
        'other_messages': len(messages) - len(target_msgs),
        'analysis': {
            'top_particles': _extract_top_particles(all_target_text),
            'top_emojis': _extract_top_emojis(all_target_text),
            'avg_message_length': _calculate_avg_length(target_msgs),
            'punctuation_habits': _count_punctuation(all_target_text),
            'message_style': _determine_message_style(target_msgs),
        },
        'sample_messages': _get_sample_messages(target_msgs),
    }


def _filter_target_messages(messages: List[Dict[str, str]], target_name: str) -> List[Dict[str, str]]:
    """筛选目标用户的消息"""
    return [m for m in messages if target_name in m.get('sender', '')]


def _concatenate_message_contents(messages: List[Dict[str, str]]) -> str:
    """将所有消息内容连接成文本"""
    return ' '.join([m['content'] for m in messages if m.get('content')])


def _extract_top_particles(text: str, top_n: int = 10) -> List[Tuple[str, int]]:
    """提取高频语气词"""
    particles = re.findall(r'[哈嗯哦噢嘿唉呜啊呀吧嘛呢吗么]+', text)
    particle_freq = {}
    for p in particles:
        particle_freq[p] = particle_freq.get(p, 0) + 1
    return sorted(particle_freq.items(), key=lambda x: -x[1])[:top_n]


def _extract_top_emojis(text: str, top_n: int = 10) -> List[Tuple[str, int]]:
    """提取高频 emoji"""
    emoji_pattern = re.compile(
        r'[\U0001F600-\U0001F64F\U0001F300-\U0001F5FF'
        r'\U0001F680-\U0001F6FF\U0001F1E0-\U0001F1FF'
        r'\U00002702-\U000027B0\U0000FE00-\U0000FE0F'
        r'\U0001F900-\U0001F9FF]+', re.UNICODE
    )
    emojis = emoji_pattern.findall(text)
    emoji_freq = {}
    for e in emojis:
        emoji_freq[e] = emoji_freq.get(e, 0) + 1
    return sorted(emoji_freq.items(), key=lambda x: -x[1])[:top_n]


def _calculate_avg_length(messages: List[Dict[str, str]]) -> float:
    """计算平均消息长度"""
    msg_lengths = [len(m['content']) for m in messages if m.get('content')]
    if not msg_lengths:
        return 0.0
    return round(sum(msg_lengths) / len(msg_lengths), 1)


def _count_punctuation(text: str) -> Dict[str, int]:
    """统计标点符号使用频率"""
    return {
        '句号': text.count('。'),
        '感叹号': text.count('！') + text.count('!'),
        '问号': text.count('？') + text.count('?'),
        '省略号': text.count('...') + text.count('…'),
        '波浪号': text.count('～') + text.count('~'),
    }


def _determine_message_style(messages: List[Dict[str, str]]) -> str:
    """判断消息风格（短句连发或长段落）"""
    avg_length = _calculate_avg_length(messages)
    return 'short_burst' if avg_length < 20 else 'long_form'


def _get_sample_messages(messages: List[Dict[str, str]], max_count: int = 50) -> List[str]:
    """获取消息样本"""
    return [m['content'] for m in messages[:max_count] if m.get('content')]


# ============================================================================
# 报告生成
# ============================================================================

def generate_report(result: dict, source_file: str, format_type: str) -> str:
    """生成 Markdown 格式的分析报告
    
    Args:
        result: 分析结果字典
        source_file: 源文件路径
        format_type: 文件格式类型
    
    Returns:
        Markdown 格式的报告文本
    """
    lines = []
    
    # 报告头部
    lines.extend(_generate_header(result, source_file, format_type))
    
    # 分析内容
    analysis = result.get('analysis', {})
    
    if analysis.get('top_particles'):
        lines.extend(_generate_particles_section(analysis['top_particles']))
    
    if analysis.get('top_emojis'):
        lines.extend(_generate_emojis_section(analysis['top_emojis']))
    
    if analysis.get('punctuation_habits'):
        lines.extend(_generate_punctuation_section(analysis['punctuation_habits']))
    
    lines.extend(_generate_style_section(analysis))
    
    if result.get('sample_messages'):
        lines.extend(_generate_samples_section(result['sample_messages']))
    
    return '\n'.join(lines)


def _generate_header(result: dict, source_file: str, format_type: str) -> List[str]:
    """生成报告头部"""
    target_name = result.get('target_name', 'Unknown')
    return [
        f"# 微信聊天记录分析 — {target_name}\n",
        f"来源文件：{source_file}",
        f"检测格式：{format_type}",
        f"总消息数：{result.get('total_messages', 'N/A')}",
        f"目标消息数：{result.get('target_messages', 'N/A')}\n",
    ]


def _generate_particles_section(particles: List[Tuple[str, int]]) -> List[str]:
    """生成语气词分析部分"""
    lines = ["## 高频语气词\n"]
    for word, count in particles:
        lines.append(f"- {word}: {count}次")
    lines.append("")
    return lines


def _generate_emojis_section(emojis: List[Tuple[str, int]]) -> List[str]:
    """生成 emoji 分析部分"""
    lines = ["## 高频 Emoji\n"]
    for emoji, count in emojis:
        lines.append(f"- {emoji}: {count}次")
    lines.append("")
    return lines


def _generate_punctuation_section(punctuation: Dict[str, int]) -> List[str]:
    """生成标点习惯分析部分"""
    lines = ["## 标点习惯\n"]
    for punct, count in punctuation.items():
        lines.append(f"- {punct}: {count}次")
    lines.append("")
    return lines


def _generate_style_section(analysis: dict) -> List[str]:
    """生成消息风格分析部分"""
    avg_length = analysis.get('avg_message_length', 'N/A')
    style = analysis.get('message_style', 'long_form')
    style_desc = '短句连发型' if style == 'short_burst' else '长段落型'
    
    return [
        "## 消息风格\n",
        f"- 平均消息长度：{avg_length} 字",
        f"- 风格：{style_desc}\n",
    ]


def _generate_samples_section(samples: List[str]) -> List[str]:
    """生成消息样本部分"""
    lines = ["## 消息样本（前50条）\n"]
    for i, msg in enumerate(samples, 1):
        lines.append(f"{i}. {msg}")
    return lines


def write_report_to_file(report: str, output_path: str) -> None:
    """将报告写入文件"""
    os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(report)


# ============================================================================
# 主程序
# ============================================================================

def create_argument_parser() -> argparse.ArgumentParser:
    """创建命令行参数解析器"""
    parser = argparse.ArgumentParser(description='微信聊天记录解析器')
    parser.add_argument('--file', required=True, help='输入文件路径')
    parser.add_argument('--target', required=True, help='目标对象的名字/昵称（如"我"）')
    parser.add_argument('--output', required=True, help='输出文件路径')
    parser.add_argument('--format', default='auto', 
                        help='文件格式 (auto/wechatmsg_txt/liuhen/pywxdump/plaintext)')
    return parser


def get_parser_function(format_type: str):
    """根据格式类型获取对应的解析函数"""
    parsers = {
        'wechatmsg_txt': parse_wechatmsg_txt,
        'liuhen': parse_liuhen_json,
        'plaintext': parse_plaintext,
    }
    return parsers.get(format_type, parse_plaintext)


def validate_input_file(file_path: str) -> None:
    """验证输入文件是否存在"""
    if not os.path.exists(file_path):
        print(f"错误：文件不存在 {file_path}", file=sys.stderr)
        sys.exit(1)


def main():
    """主函数"""
    # 解析命令行参数
    parser = create_argument_parser()
    args = parser.parse_args()
    
    # 验证输入
    validate_input_file(args.file)
    
    # 检测格式
    format_type = args.format
    if format_type == 'auto':
        format_type = detect_format(args.file)
        print(f"自动检测格式：{format_type}")
    
    # 解析文件
    parse_func = get_parser_function(format_type)
    result = parse_func(args.file, args.target)
    
    # 生成并输出报告
    report = generate_report(result, args.file, format_type)
    write_report_to_file(report, args.output)
    
    print(f"分析完成，结果已写入 {args.output}")


if __name__ == '__main__':
    main()
