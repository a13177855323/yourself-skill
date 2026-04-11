#!/usr/bin/env python3
"""聊天解析器公共模块

提供微信和 QQ 聊天记录解析的公共功能，包括消息分析和报告生成。
"""

import re
import os
from typing import List, Dict, Tuple, Optional


def analyze_messages(messages: list, target_name: str) -> dict:
    """分析消息列表，提取关键特征
    
    Args:
        messages: 消息列表，每条消息包含 timestamp, sender, content
        target_name: 目标用户名称（用于筛选消息）
    
    Returns:
        包含分析结果的字典
    """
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
        },
        'sample_messages': [m['content'] for m in target_msgs[:50] if m.get('content')],
        'raw_text': all_target_text[:10000],
    }


def write_analysis_report(
    output_path: str,
    title: str,
    source_info: dict,
    result: dict,
    include_raw: bool = False
) -> None:
    """写入分析报告
    
    Args:
        output_path: 输出文件路径
        title: 报告标题
        source_info: 来源信息字典，包含 file, format 等
        result: 分析结果字典
        include_raw: 是否包含原始文本
    """
    os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(f"# {title} — {result.get('target_name', 'Unknown')}\n\n")
        
        if source_info.get('file'):
            f.write(f"来源文件：{source_info['file']}\n")
        if source_info.get('format'):
            f.write(f"检测格式：{source_info['format']}\n")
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
        f.write(f"- 风格：{'短句连发型' if analysis.get('message_style') == 'short_burst' else '长段落型'}\n\n")

        if result.get('sample_messages'):
            f.write("## 消息样本（前50条）\n")
            for i, msg in enumerate(result['sample_messages'], 1):
                f.write(f"{i}. {msg}\n")
        
        if include_raw and result.get('raw_text'):
            f.write("\n## 原始文本（截取）\n\n")
            f.write(result['raw_text'][:10000])


def parse_timestamp_line(line: str, pattern: re.Pattern) -> Optional[Tuple[str, str, str]]:
    """解析时间戳行
    
    Args:
        line: 输入行
        pattern: 正则表达式模式
    
    Returns:
        (timestamp, sender, content_prefix) 或 None
    """
    match = pattern.match(line)
    if match:
        groups = match.groups()
        if len(groups) >= 2:
            timestamp = groups[0]
            sender = groups[1].strip()
            return timestamp, sender, ''
    return None
