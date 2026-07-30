#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PDF题目解析引擎
===============
从PDF中提取题目、选项、答案、解析和题图，结构化入库。
支持：错题本PDF、好题集萃PDF、各类教辅PDF

使用方式:
    from pdf_parser import parse_pdf_to_questions
    questions = parse_pdf_to_questions("path/to/file.pdf", "output_dir")
"""

import os
import re
import json
import uuid
import tempfile
from pathlib import Path

try:
    import pdfplumber
    HAS_PDFPLUMBER = True
except ImportError:
    HAS_PDFPLUMBER = False

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False


# ==================== 题型关键词 ====================

TYPE_PATTERNS = {
    '单选': ['单选', '单选题', '选择题', '单项选择'],
    '多选': ['多选', '多选题', '多项选择'],
    '实验': ['实验', '实验题', '实验探究'],
    '计算': ['计算', '计算题', '解答题', '综合题', '简答题'],
}

DIFFICULTY_KEYWORDS = {
    1: ['基础', '简单', '容易', '易', '★'],
    2: ['中档', '中等', '适中', '★★', '★★★'],
    3: ['压轴', '困难', '难', '★★★★', '★★★★★', '压轴'],
}

CHAPTER_KEYWORDS = {
    '力学': ['力学', '力', '牛顿', '重力', '弹力', '摩擦', '受力'],
    '运动学': ['运动学', '匀变速', '自由落体', '加速度', '位移', '速度'],
    '曲线运动': ['曲线运动', '平抛', '圆周', '向心', '抛体'],
    '相互作用': ['相互作用', '力与平衡', '共点力', '合力', '分力'],
    '牛顿运动定律': ['牛顿运动定律', '牛顿定律', '牛二', 'F=ma'],
    '能量': ['能量', '功', '功率', '动能', '势能', '机械能', '守恒'],
    '动量': ['动量', '冲量', '碰撞', '爆炸', '反冲'],
    '电磁学': ['电场', '磁场', '电磁', '库仑', '洛伦兹', '安培'],
    '恒定电流': ['电流', '电阻', '电压', '欧姆', '电路', '电功'],
    '电磁感应': ['电磁感应', '感应', '法拉第', '楞次', '自感', '涡流'],
    '交变电流': ['交变', '交流', '变压器', '正弦'],
    '热学': ['热学', '温度', '气体', '分子', '热力', '熵'],
    '光学': ['光学', '折射', '反射', '干涉', '衍射', '光'],
    '原子物理': ['原子', '量子', '光子', '光电', '核', '衰变'],
    '实验': ['实验', '探究', '验证', '测量'],
}

OPTION_LABELS = ['A', 'B', 'C', 'D', 'E', 'F']


def extract_text_from_pdf(pdf_path):
    """使用pdfplumber提取PDF文本内容"""
    if not HAS_PDFPLUMBER:
        print("警告: pdfplumber未安装，尝试使用PyPDF2...")
        return extract_text_fallback(pdf_path)

    text_pages = []
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text() or ''
                text_pages.append(page_text)
        return text_pages
    except Exception as e:
        print(f"pdfplumber解析失败: {e}")
        return extract_text_fallback(pdf_path)


def extract_text_fallback(pdf_path):
    """使用PyPDF2回退方案"""
    try:
        from PyPDF2 import PdfReader
        reader = PdfReader(pdf_path)
        return [page.extract_text() or '' for page in reader.pages]
    except ImportError:
        try:
            from pdfminer.high_level import extract_text
            full_text = extract_text(pdf_path)
            return [full_text]
        except ImportError:
            print("未安装任何PDF解析库！请安装: pip install pdfplumber")
            return []


def extract_images_from_pdf(pdf_path, output_dir, page_num=None):
    """
    从PDF中提取图片
    返回图片文件路径列表
    """
    images = []
    img_output_dir = os.path.join(output_dir, 'questions')
    os.makedirs(img_output_dir, exist_ok=True)

    try:
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(pdf_path)
        pages_to_process = [page_num] if page_num is not None else range(len(pdf))

        for i in pages_to_process:
            page = pdf[i]
            bitmap = page.render(scale=2)  # 2x分辨率
            img_bytes = bitmap.encode('jpg')
            img_name = f"q_img_{uuid.uuid4().hex[:8]}_{i}.jpg"
            img_path = os.path.join(img_output_dir, img_name)
            with open(img_path, 'wb') as f:
                f.write(img_bytes)
            images.append({
                'path': img_name,
                'page': i,
                'caption': f'图{i+1}'
            })
            print(f"  提取页面{i+1}的图片: {img_name}")
        pdf.close()
    except ImportError:
        print("  pypdfium2未安装，跳过图片提取。安装: pip install pypdfium2")
    except Exception as e:
        print(f"  图片提取失败: {e}")

    return images


def detect_question_type(text):
    """检测题型"""
    for qtype, keywords in TYPE_PATTERNS.items():
        for kw in keywords:
            if kw in text[:100]:
                return qtype
    return '单选'  # 默认


def detect_difficulty(text):
    """检测难度"""
    for level, keywords in DIFFICULTY_KEYWORDS.items():
        for kw in keywords:
            if kw in text:
                return level
    return 1  # 默认基础


def detect_category(text):
    """检测所属知识点分类"""
    scores = {}
    for cat, keywords in CHAPTER_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw in text)
        if score > 0:
            scores[cat] = score
    if scores:
        return max(scores, key=scores.get)
    return '力学'  # 默认


def extract_options(text):
    """从文本中提取选项 (A. xxx B. xxx C. xxx D. xxx)"""
    options = {}
    # 匹配 "A. xxx" 或 "A、xxx" 或 "A: xxx" 模式
    option_pattern = re.compile(
        r'(?:^|\n|[。；;])\s*'
        r'([A-D])\s*[.、:：）)]\s*'
        r'([^\n]*?(?=[。；;]?\s*[A-D]\s*[.、:：）)]|$))',
        re.MULTILINE
    )
    matches = option_pattern.findall(text)
    if len(matches) >= 2:
        for label, content in matches:
            content = content.strip()
            if content:
                options[label] = content

    # 另一种模式：逐行解析
    if len(options) < 2:
        lines = text.split('\n')
        for line in lines:
            line = line.strip()
            m = re.match(r'^([A-D])\s*[.、:：）)]\s*(.+)$', line)
            if m:
                options[m.group(1)] = m.group(2).strip()

    return options


def extract_answer(text):
    """尝试提取答案"""
    patterns = [
        r'[答|答案|参考答案][案]?\s*[：:]\s*([A-D]+)',
        r'答案?\s*[：:]\s*([A-D]+)',
        r'参考[答|答案]\s*[：:]\s*([A-D]+)',
        r'正确[答|答案]\s*[：:]\s*([A-D]+)',
        r'【答[案]?\】\s*([A-D]+)',
        r'答案?：([A-D]+)',
    ]
    for pattern in patterns:
        m = re.search(pattern, text)
        if m:
            return m.group(1)
    return ''


def extract_solution(text):
    """尝试提取解析"""
    patterns = [
        r'[解|解析|详解|解答][析]?\s*[：:]\s*(.+?)(?=\n\n|\Z)',
        r'【解[析]?\】\s*(.+?)(?=\n\n|\Z)',
        r'解析?：(.+?)(?=\n\n|\Z)',
        r'解题思路[：:]\s*(.+?)(?=\n\n|\Z)',
    ]
    for pattern in patterns:
        m = re.search(pattern, text, re.DOTALL)
        if m:
            return m.group(1).strip()
    return ''


def detect_source(text):
    """检测题目来源"""
    patterns = [
        r'来源[：:]\s*(.+?)(?=\n)',
        r'出处[：:]\s*(.+?)(?=\n)',
        r'（(.+?题)）',
        r'源自(.+?)(?=[，。\n])',
    ]
    for pattern in patterns:
        m = re.search(pattern, text)
        if m:
            return m.group(1).strip()
    return ''


def split_questions(text_pages):
    """
    将PDF文本分割为独立题目
    按"题号+."或"第x题"或"---"分割
    """
    full_text = '\n'.join(text_pages)

    # 尝试多种分割模式
    separators = [
        r'\n\s*(\d+)[、.．）)]\s*(?=[^\n]*?[题])',
        r'\n\s*第(\d+)题',
        r'-{3,}',
        r'\n\s*(\d+)\s*\n',
    ]

    segments = []
    for sep in separators:
        parts = re.split(sep, full_text)
        if len(parts) > 3:  # 成功分割
            segments = []
            current = parts[0]
            for i in range(1, len(parts), 2):
                if i + 1 < len(parts):
                    segments.append((parts[i], parts[i+1]))
                else:
                    segments.append((parts[i], ''))
            if segments:
                break

    if not segments:
        # 简单按双换行分割
        segments = []
        blocks = re.split(r'\n\s*\n', full_text)
        for i, block in enumerate(blocks, 1):
            if len(block.strip()) > 20:  # 忽略太短的块
                segments.append((str(i), block))

    return segments


def parse_pdf_to_questions(pdf_path, output_dir, category_map=None):
    """
    解析PDF为结构化题目数据

    参数:
        pdf_path: PDF文件路径
        output_dir: 输出目录（图片保存到此目录的questions/子目录）
        category_map: 分类ID映射 {分类名: id}

    返回:
        questions_data: 题目数据列表，每个元素是dict
    """
    if not os.path.exists(pdf_path):
        raise FileNotFoundError(f"PDF文件未找到: {pdf_path}")

    filename = os.path.basename(pdf_path)
    print(f"\n📄 正在解析: {filename}")
    print("=" * 50)

    # 提取文本
    text_pages = extract_text_from_pdf(pdf_path)
    if not text_pages or all(not p.strip() for p in text_pages):
        print("⚠️  未能提取到文本内容，尝试作为纯图片PDF处理...")
        # 纯图片PDF，以页为单位
        return [{
            'title': f'{filename} - 第{i+1}页',
            'content': f'[该题来自图片PDF: {filename}，第{i+1}页，请查看原图]',
            'question_type': '计算',
            'difficulty_level': 1,
            'source_type': '',
            'source': filename,
            'options': {},
            'answer': '',
            'solution': '',
            'images': extract_images_from_pdf(pdf_path, output_dir, i),
        } for i in range(len(text_pages))]

    # 分割题目
    segments = split_questions(text_pages)
    print(f"  识别到 {len(segments)} 个题目片段")

    # 提取题图
    images = extract_images_from_pdf(pdf_path, output_dir)

    questions_data = []
    for i, (num, text) in enumerate(segments):
        text = text.strip()
        if len(text) < 10:
            continue

        # 提取选项
        options = extract_options(text)

        # 提取答案和解析
        answer = extract_answer(text)
        solution = extract_solution(text)

        # 判断题型
        q_type = detect_question_type(text)
        if not options and q_type in ('单选', '多选'):
            q_type = '计算'

        # 生成标题
        title_text = text[:60].replace('\n', ' ').strip()
        title = f"{filename.replace('.pdf','')} 第{num}题"

        # 清理文本(移除答案/解析部分，保留题干)
        content = clean_question_text(text, q_type)

        # 检测来源
        source_type = '经典母题'
        if '高考' in text or '真题' in text:
            source_type = '高考真题'
        elif '模拟' in text or '联考' in text or '质检' in text:
            source_type = '名校模考'

        # 检测难度
        diff = detect_difficulty(text)
        if '压轴' in text or '难' in text:
            diff = 3
        elif '基础' in text or '易' in text:
            diff = 1
        elif diff == 1:
            diff = 2

        question_data = {
            'title': title,
            'content': content,
            'question_type': q_type,
            'difficulty_level': diff,
            'source_type': source_type,
            'source': detect_source(text) or filename,
            'options': options,
            'answer': answer,
            'solution': solution,
            'images': images if i == 0 else [],  # 第0题附带首页图
        }
        questions_data.append(question_data)
        print(f"  ✓ 第{num}题 [{q_type}] {title[:40]}...")

    print(f"  ✅ 共解析 {len(questions_data)} 道题目\n")
    return questions_data


def clean_question_text(text, q_type):
    """
    清理题干文本：移除答案、解析等杂项
    """
    # 移除答案部分
    text = re.sub(r'[答|答案|参考答案].*', '', text, flags=re.DOTALL)
    text = re.sub(r'【答[案]?\】.*', '', text, flags=re.DOTALL)
    text = re.sub(r'解析[：:].*', '', text, flags=re.DOTALL)
    text = re.sub(r'【解析\】.*', '', text, flags=re.DOTALL)

    # 如果是选择题且已有选项，只保留题干+选项
    if q_type in ('单选', '多选'):
        # 找到第一个选项标记之前的内容作为题干
        option_positions = []
        for label in OPTION_LABELS:
            m = re.search(rf'{label}\s*[.、:：）)]', text)
            if m:
                option_positions.append(m.start())
        if option_positions:
            stem_end = min(option_positions)
            # 保留题干
            pass  # 整个文本保留，选项会单独存储

    return text.strip()


# ==================== 批量导入 ====================

def batch_import_from_folder(folder_path, output_dir, category_map=None):
    """
    批量导入文件夹中所有PDF

    参数:
        folder_path: PDF文件夹路径（递归搜索）
        output_dir: 图片输出目录
        category_map: 分类映射

    返回:
        all_data: 所有题目数据
    """
    all_data = []
    pdf_files = []
    for root, dirs, files in os.walk(folder_path):
        for f in files:
            if f.lower().endswith('.pdf'):
                pdf_files.append(os.path.join(root, f))

    print(f"\n📚 发现 {len(pdf_files)} 个PDF文件")
    for pdf_path in sorted(pdf_files):
        try:
            data = parse_pdf_to_questions(pdf_path, output_dir, category_map)
            all_data.extend(data)
        except Exception as e:
            print(f"❌ 解析失败 {pdf_path}: {e}")

    print(f"\n{'='*50}")
    print(f"📊 汇总: 共解析 {len(all_data)} 道题目")
    print(f"{'='*50}")
    return all_data


if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1:
        pdf_path = sys.argv[1]
        output_dir = sys.argv[2] if len(sys.argv) > 2 else os.getcwd()
        questions = parse_pdf_to_questions(pdf_path, output_dir)
        print(json.dumps(questions, ensure_ascii=False, indent=2))
    else:
        print("用法: python pdf_parser.py <pdf路径> [输出目录]")
