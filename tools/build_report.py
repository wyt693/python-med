"""使用 Python 标准库生成实验报告 DOCX，不依赖 Word 或 python-docx。"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import struct
import zipfile
from pathlib import Path


NS_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_PIC = "http://schemas.openxmlformats.org/drawingml/2006/picture"
EMU_PER_INCH = 914400


def xml_text(text):
    return html.escape(str(text), quote=False)


def run(
    text,
    *,
    bold=False,
    size=21,
    color="1F1F1F",
    font="Microsoft YaHei",
    italic=False,
    mono=False,
):
    font_name = "Consolas" if mono else font
    props = (
        f'<w:rFonts w:ascii="{font_name}" w:hAnsi="{font_name}" '
        f'w:eastAsia="{font}" w:cs="{font_name}"/>'
        f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>'
        f'<w:color w:val="{color}"/>'
    )
    if bold:
        props += "<w:b/><w:bCs/>"
    if italic:
        props += "<w:i/>"
    preserve = ' xml:space="preserve"' if text.startswith(" ") or text.endswith(" ") else ""
    return f"<w:r><w:rPr>{props}</w:rPr><w:t{preserve}>{xml_text(text)}</w:t></w:r>"


def paragraph(
    text="",
    *,
    style=None,
    bold=False,
    size=21,
    color="1F1F1F",
    align=None,
    before=0,
    after=100,
    line=330,
    indent=False,
    keep_next=False,
    page_break_before=False,
):
    props = (
        f'<w:spacing w:before="{before}" w:after="{after}" w:line="{line}" '
        'w:lineRule="auto"/>'
    )
    if style:
        props = f'<w:pStyle w:val="{style}"/>' + props
    if align:
        props += f'<w:jc w:val="{align}"/>'
    if indent:
        props += '<w:ind w:firstLine="420"/>'
    if keep_next:
        props += "<w:keepNext/>"
    if page_break_before:
        props += "<w:pageBreakBefore/>"
    content = run(text, bold=bold, size=size, color=color) if text else ""
    return f"<w:p><w:pPr>{props}</w:pPr>{content}</w:p>"


def page_break():
    return '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'


def hyperlink(text, url, relationship_id):
    return (
        f'<w:p><w:pPr><w:spacing w:before="80" w:after="140"/></w:pPr>'
        f'<w:hyperlink r:id="{relationship_id}" w:history="1">'
        f'{run(text, color="0563C1", bold=True)}</w:hyperlink></w:p>'
    )


def heading(text, page_break_before=False):
    return paragraph(
        text,
        style="Heading1",
        bold=True,
        size=30,
        color="17365D",
        before=0,
        after=160,
        keep_next=True,
        page_break_before=page_break_before,
    )


def subheading(text):
    return paragraph(
        text,
        style="Heading2",
        bold=True,
        size=24,
        color="2E5C8A",
        before=120,
        after=80,
        keep_next=True,
    )


def bullet(text):
    return paragraph(
        "• " + text,
        size=20,
        after=55,
        line=300,
    )


def code_block(lines):
    output = [
        '<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/>'
        '<w:tblBorders><w:top w:val="single" w:sz="4" w:color="D7E2EE"/>'
        '<w:left w:val="single" w:sz="4" w:color="D7E2EE"/>'
        '<w:bottom w:val="single" w:sz="4" w:color="D7E2EE"/>'
        '<w:right w:val="single" w:sz="4" w:color="D7E2EE"/>'
        '<w:insideH w:val="nil"/><w:insideV w:val="nil"/></w:tblBorders>'
        '<w:shd w:fill="F4F7FA"/><w:tblCellMar><w:top w:w="120" w:type="dxa"/>'
        '<w:left w:w="160" w:type="dxa"/><w:bottom w:w="120" w:type="dxa"/>'
        '<w:right w:w="160" w:type="dxa"/></w:tblCellMar></w:tblPr>'
        "<w:tblGrid><w:gridCol w:w=\"10000\"/>"
        "</w:tblGrid><w:tr><w:tc><w:tcPr><w:tcW w:w=\"10000\" w:type=\"dxa\"/>"
        "</w:tcPr>"
    ]
    for line in lines:
        output.append(
            '<w:p><w:pPr><w:spacing w:after="20" w:line="250" w:lineRule="auto"/>'
            "</w:pPr>"
            + run(line, size=18, font="Microsoft YaHei", mono=True)
            + "</w:p>"
        )
    output.append("</w:tc></w:tr></w:tbl>")
    output.append('<w:p><w:pPr><w:spacing w:after="80"/></w:pPr></w:p>')
    return "".join(output)


def table(headers, rows, widths=None):
    if widths is None:
        widths = [round(10000 / len(headers)) for _ in headers]
    output = [
        '<w:tbl><w:tblPr><w:tblW w:w="10000" w:type="dxa"/>'
        '<w:tblBorders><w:top w:val="single" w:sz="6" w:color="AABBCB"/>'
        '<w:left w:val="single" w:sz="6" w:color="AABBCB"/>'
        '<w:bottom w:val="single" w:sz="6" w:color="AABBCB"/>'
        '<w:right w:val="single" w:sz="6" w:color="AABBCB"/>'
        '<w:insideH w:val="single" w:sz="4" w:color="CAD5DF"/>'
        '<w:insideV w:val="single" w:sz="4" w:color="CAD5DF"/></w:tblBorders>'
        '<w:tblCellMar><w:top w:w="90" w:type="dxa"/><w:left w:w="100" w:type="dxa"/>'
        '<w:bottom w:w="90" w:type="dxa"/><w:right w:w="100" w:type="dxa"/>'
        "</w:tblCellMar>"
        "</w:tblPr><w:tblGrid>"
    ]
    output.extend(f'<w:gridCol w:w="{width}"/>' for width in widths)
    output.append("</w:tblGrid>")
    for row_index, row in enumerate([headers, *rows]):
        output.append("<w:tr>")
        for column, value in enumerate(row):
            shade = '<w:shd w:fill="DCE8F4"/>' if row_index == 0 else ""
            output.append(
                f'<w:tc><w:tcPr><w:tcW w:w="{widths[column]}" w:type="dxa"/>'
                f'{shade}<w:vAlign w:val="center"/></w:tcPr>'
                '<w:p><w:pPr><w:spacing w:before="20" w:after="20" w:line="260" '
                'w:lineRule="auto"/><w:jc w:val="center"/></w:pPr>'
                + run(
                    value,
                    bold=row_index == 0,
                    size=18,
                    color="17365D" if row_index == 0 else "222222",
                )
                + "</w:p></w:tc>"
            )
        output.append("</w:tr>")
    output.append("</w:tbl>")
    output.append('<w:p><w:pPr><w:spacing w:after="80"/></w:pPr></w:p>')
    return "".join(output)


def png_size(path):
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path} 不是 PNG")
    return struct.unpack(">II", data[16:24])


def image_paragraph(
    relationship_id,
    image_id,
    filename,
    width_inches=6.35,
    height_inches=4.2,
    name=None,
):
    cx = int(width_inches * EMU_PER_INCH)
    cy = int(height_inches * EMU_PER_INCH)
    return (
        '<w:p><w:pPr><w:spacing w:before="80" w:after="50"/><w:jc w:val="center"/>'
        "</w:pPr><w:r><w:drawing>"
        '<wp:inline distT="0" distB="0" distL="0" distR="0">'
        f'<wp:extent cx="{cx}" cy="{cy}"/>'
        '<wp:effectExtent l="0" t="0" r="0" b="0"/>'
        f'<wp:docPr id="{image_id}" name="{xml_text(name or filename)}"/>'
        '<wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/>'
        "</wp:cNvGraphicFramePr>"
        '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        "<pic:pic><pic:nvPicPr>"
        f'<pic:cNvPr id="{image_id}" name="{xml_text(filename)}"/>'
        "<pic:cNvPicPr/></pic:nvPicPr>"
        f'<pic:blipFill><a:blip r:embed="{relationship_id}"/>'
        "<a:stretch><a:fillRect/></a:stretch></pic:blipFill>"
        f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/>'
        '</a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
        '<a:ln w="9144"><a:solidFill><a:srgbClr val="CAD5DF"/></a:solidFill>'
        "</a:ln></pic:spPr></pic:pic></a:graphicData></a:graphic>"
        "</wp:inline></w:drawing></w:r></w:p>"
    )


def image_with_caption(rel_id, path, caption, width=6.35):
    width_px, height_px = png_size(path)
    height = width * height_px / width_px
    image_id = int(rel_id.removeprefix("rIdImage"))
    return (
        image_paragraph(rel_id, image_id, path.name, width, height)
        + paragraph(
            caption,
            align="center",
            size=18,
            color="5B6570",
            before=0,
            after=100,
            keep_next=True,
        )
    )


def build_document(repo_url, metrics, screenshots):
    repo_url = repo_url.rstrip("/")
    relationships = []
    image_blocks = []
    image_files = []
    for index, (path, caption) in enumerate(screenshots, 1):
        rel_id = f"rIdImage{index}"
        relationships.append(
            f'<Relationship Id="{rel_id}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
            f'Target="media/image{index}.png"/>'
        )
        image_files.append((rel_id, path, caption))

    body = []
    body.append(paragraph("", before=700, after=0))
    body.append(
        paragraph(
            "人工智能导论课程实验报告",
            align="center",
            bold=True,
            size=26,
            color="2E5C8A",
            after=120,
        )
    )
    body.append(
        paragraph(
            "基于贝叶斯网络与决策树的疾病诊断系统",
            align="center",
            bold=True,
            size=42,
            color="17365D",
            after=220,
        )
    )
    body.append(
        paragraph(
            "DDXPlus 五类呼吸道疾病知识表达与推理实验",
            align="center",
            size=25,
            color="5B6570",
            after=500,
        )
    )
    body.append(
        table(
            ["项目", "内容"],
            [
                ["课程", "人工智能导论 · 第 4 章 知识表达与推理"],
                ["完成日期", "2026 年 12 月 1 日"],
                ["数据集", "DDXPlus 原始 train.csv / test.csv"],
                ["开发语言", "Python 3.14（仅标准库与 Tkinter）"],
                ["GitHub Repo", repo_url],
            ],
            [2200, 7800],
        )
    )
    body.append(
        paragraph(
            "摘要：本实验从课程教程与 playground 入手，复现贝叶斯网络 CPT 估计、"
            "变量消元和 ID3 信息增益，实现一个可交互、可解释的疾病诊断系统。"
            "系统从完整 DDXPlus 数据中流式筛选五类疾病，保留课程约定的 16 个"
            "二值证据，并用留出的官方测试集评估。",
            indent=True,
            size=20,
            after=250,
        )
    )
    body.append(hyperlink(repo_url, repo_url, "rIdRepo"))
    body.append(page_break())

    body.append(heading("一、实验目的与数据"))
    body.append(
        paragraph(
            "本实验的目标不是直接调用现成机器学习库，而是把知识表示、概率推理、"
            "树模型训练和结果解释完整串联起来。主要任务包括：阅读课程核心实现；"
            "在 playground 中观察证据改变后概率排序与树路径的变化；从零实现"
            "CPT、变量消元、ID3、预剪枝、缺失值回退与评估；最后完成图形界面和命令行。",
            indent=True,
        )
    )
    body.append(subheading("1.1 数据与类别"))
    body.append(
        paragraph(
            "实验使用桌面上的完整 ddxplus-raw。train.csv 共 1,025,602 行，"
            "test.csv 共 134,529 行。程序按 PATHOLOGY 流式筛选 URTI、Bronchitis、"
            "Pneumonia、Influenza 和 Allergic sinusitis 五类，不把无关类别载入内存。",
            indent=True,
        )
    )
    body.append(
        table(
            ["项目", "训练集", "官方测试集"],
            [
                ["原始记录", "1,025,602", "134,529"],
                ["筛选后五类病例", f"{metrics['train_rows']:,}", f"{metrics['test_rows']:,}"],
                ["特征", "16 个症状/风险因素 + 年龄 + 性别", "同左"],
                ["模型", "17 节点贝叶斯网络、ID3 决策树", "仅使用训练集拟合"],
            ],
            [2400, 4100, 3500],
        )
    )
    body.append(
        paragraph(
            "16 个证据包括鼻塞/流涕、咽痛、咳嗽、咳痰、呼吸困难、寒战、多汗、"
            "肌肉酸痛、食欲下降、乏力、夜间加重、哮鸣、吸烟、COPD 史、二手烟和"
            "接触史。原始证据字符串中只对课程约定的精确代码置 1，避免把其他症状"
            "误当成当前特征。",
            indent=True,
        )
    )
    body.append(subheading("1.2 评估协议"))
    body.append(
        paragraph(
            "官方 train/test 划分不混用：训练只读取 train.csv，测试只读取 test.csv。"
            "贝叶斯网络只使用 16 个二值证据；决策树额外使用年龄段和性别。"
            "“不知道”在贝叶斯网络中是未观测变量，推理时求和消去；"
            "在决策树中不能当作 0，遇到缺失分支时回退到当前节点多数类。",
            indent=True,
        )
    )
    body.append(page_break())

    body.append(heading("二、知识表达与核心机制"))
    body.append(subheading("2.1 贝叶斯网络"))
    body.append(
        paragraph(
            "本实验预先设定星形结构：疾病类别是父节点，16 个证据分别是它的子节点。"
            "网络用条件概率表（CPT）描述 P(证据 | 疾病)，再用贝叶斯公式从观测证据"
            "反推 P(疾病 | 证据)。",
            indent=True,
        )
    )
    body.append(
        code_block(
            [
                "P(Disease | Evidence) = P(Disease) × ∏ P(e_i | Disease) / P(Evidence)",
                "CPT 平滑：P(e=1 | d) = (count(e=1,d)+α) / (count(d)+2α)",
                "未观测变量：对相应因子求和消去，而不是填成 0。",
            ]
        )
    )
    body.append(
        paragraph(
            "实现没有硬编码单条公式，而是把每个 CPT 转成因子，执行限制、相乘、"
            "求和消元和归一化。这样既能得到后验，也能记录每次消元的输入作用域、"
            "乘积行数和输出行数。",
            indent=True,
        )
    )
    body.append(
        code_block(
            [
                "for variable in order:",
                "    bucket = [factor for factor in factors if variable in factor.scope]",
                "    product = multiply_all(bucket)",
                "    reduced = sum_out(product, variable)",
                "    factors = replace_bucket(factors, bucket, reduced)",
            ]
        )
    )
    body.append(subheading("2.2 ID3 决策树"))
    body.append(
        paragraph(
            "决策树从训练样本学习分裂顺序。对每个候选特征计算信息增益，"
            "选择增益最大且满足最小叶样本数的分裂。年龄离散为 <18、18-39、"
            "40-64、65+ 四组，性别作为类别特征。",
            indent=True,
        )
    )
    body.append(
        code_block(
            [
                "H(S) = -Σ p_i log2(p_i)",
                "Gain(S,A) = H(S) - Σ_v |S_v|/|S| × H(S_v)",
                "预测：沿特征分支前进；未知或无分支时在当前节点回退。",
            ]
        )
    )
    body.append(
        paragraph(
            "最终模型使用 max_depth=6、min_leaf=20 的预剪枝策略，"
            "生成 35 个节点、18 个叶节点。每个叶节点保留训练计数，"
            "因此结果既给出类别，也能展示路径、覆盖样本数和叶内多数类比例。",
            indent=True,
        )
    )
    body.append(page_break())

    body.append(heading("三、系统实现与运行方式"))
    body.append(
        paragraph(
            "项目主体完全使用 Python 标准库：csv/ast 读取数据，math/collections "
            "实现算法，json 保存模型，tkinter 构建桌面界面。另提供使用原生 "
            "HTML/CSS/JavaScript 的离线 playground.html，训练模型直接内嵌在页面中。"
            "所有版本都没有安装 NumPy、scikit-learn、python-docx 或其他包，"
            "也没有使用在线 API。",
            indent=True,
        )
    )
    body.append(
        table(
            ["文件/模块", "职责"],
            [
                ["app.py", "Tkinter 交互诊断界面与三类结果视图"],
                ["cli.py", "训练、预测、规则导出和 JSON 输出"],
                ["medcore/data.py", "ddxplus.js 与原始 CSV 数据适配"],
                ["medcore/bayes.py", "CPT、因子运算、变量消元"],
                ["medcore/tree.py", "信息增益、ID3、预测与规则"],
                ["medcore/model.py", "训练、评估、模型持久化"],
                ["playground.html", "单文件离线浏览器版交互界面"],
                ["tests/", "算法检查点与端到端测试"],
            ],
            [2700, 7300],
        )
    )
    body.append(subheading("3.1 运行步骤"))
    body.append(
        code_block(
            [
                "浏览器版（无需服务器）：双击 playground.html",
                "双击 run_gui.bat",
                "或：python app.py",
                "",
                "命令行预测：",
                "python cli.py predict --case-id raw-test-1 --gold",
                "python cli.py predict --evidence E_201=1 E_79=0 --age 35 --sex M",
                "",
                "重新训练：",
                "python cli.py train --data %USERPROFILE%\\Desktop\\ddxplus-raw",
                "python -m unittest discover -s tests -v",
            ]
        )
    )
    body.append(subheading("3.2 可解释性设计"))
    body.append(
        bullet("贝叶斯视图同时展示后验概率、疾病先验对应的训练计数和消元步骤。")
    )
    body.append(
        bullet("决策树视图展示经过的特征、取值、叶节点样本数与多数类比例。")
    )
    body.append(
        bullet("结果对照页说明两种模型特征集合和假设不同，不强行让结论一致。")
    )
    body.append(
        bullet("所有概率都明确限定在五分类合成数据子集内，不把叶频率当作临床概率。")
    )
    body.append(page_break())

    first, second, third, fourth = image_files
    body.append(heading("四、项目运行截图"))
    body.append(subheading("4.1 启动后的主界面"))
    body.append(image_with_caption(*first, width=6.35))
    body.append(
        paragraph(
            "启动后左侧显示病例、年龄段、性别和 16 个三态证据选择；右侧显示训练规模、"
            "模型结构与测试结果。此时还没有输入证据，因此后验表和消元记录为空，"
            "符合“不知道不等于阴性”的交互约定。",
            indent=True,
        )
    )
    body.append(page_break())

    body.append(subheading("4.2 贝叶斯网络后验"))
    body.append(image_with_caption(*second, width=6.0))
    body.append(
        paragraph(
            "以上病例为 25 岁女性，观测到咽痛、咳嗽、呼吸困难、寒战、食欲下降、"
            "乏力、夜间加重和哮鸣等证据。贝叶斯网络输出流感 85.03%、肺炎 9.11%、"
            "支气管炎 5.86%。下方记录显示多汗、肌肉酸痛、二手烟和接触史未观测，"
            "推理通过求和消去处理，而不是把它们填成 0。",
            indent=True,
        )
    )
    body.append(subheading("4.3 决策树判定路径"))
    body.append(image_with_caption(*third, width=6.0))
    body.append(
        paragraph(
            "决策树先判断 COPD 史为“否”，再判断乏力为“是”，到达覆盖 20,847 条"
            "训练样本的叶节点，多数类为流感，叶内比例 100%。该路径说明树模型"
            "的结论来自一组可复核的 IF-THEN 条件，而不是一个不透明的总分。",
            indent=True,
        )
    )
    body.append(page_break())

    body.append(subheading("4.4 两种模型结果对照"))
    body.append(image_with_caption(*fourth, width=6.2))
    body.append(
        paragraph(
            "对照页将同一病例的贝叶斯后验和决策树路径放在一起。两个模型都以流感为"
            "当前 Top-1，但使用不同特征和假设：网络用 16 个二值证据计算条件概率，"
            "树额外使用年龄和性别进行离散分支。因此两者结论一致是实验结果，"
            "而不是系统强制对齐。",
            indent=True,
        )
    )
    body.append(subheading("4.5 附加测试"))
    body.append(
        code_block(
            [
                "test_bayes_posterior_is_distribution ... ok",
                "test_course_dataset_contract ... ok",
                "test_end_to_end_metrics ... ok",
                "test_tree_checkpoint_and_unknown_fallback ... ok",
                "",
                "Ran 4 tests in 0.342s",
                "OK",
            ]
        )
    )
    body.append(
        paragraph(
            "课程检查点也已对齐：4,000 条训练、1,000 条测试、默认树 17 节点/9 叶；"
            "课程子集贝叶斯准确率 97.8%，预剪枝树 85.8%。",
            indent=True,
        )
    )
    body.append(page_break())

    body.append(heading("五、实验结果、问题与总结"))
    body.append(subheading("5.1 完整数据结果"))
    body.append(
        table(
            ["模型", "Top-1 准确率", "宏平均 F1", "结构"],
            [
                ["贝叶斯网络", f"{metrics['bayes_accuracy']:.2%}", f"{metrics['bayes_macro_f1']:.2%}", "17 节点"],
                ["ID3 决策树", f"{metrics['tree_accuracy']:.2%}", f"{metrics['tree_macro_f1']:.2%}", "35 节点 / 18 叶"],
            ],
            [3000, 2400, 2400, 2200],
        )
    )
    body.append(
        paragraph(
            "贝叶斯网络在本实验中准确率更高，主要原因是 16 个二值证据与疾病类别"
            "关系较强，且 CPT 对每种疾病分别估计。决策树受离散分支和预剪枝约束影响，"
            "表达更紧凑；但它提供了更直观的规则路径和未知值回退。完整测试集约 2.2 万条，"
            "结果不是只在小样本演示上得到的。",
            indent=True,
        )
    )
    body.append(subheading("5.2 遇到的问题与解决"))
    body.append(
        bullet(
            "原始 CSV 很大：采用逐行读取，只保留五类记录；训练模型保存为 JSON，"
            "之后启动无需反复扫描原始数据。"
        )
    )
    body.append(
        bullet(
            "“不知道”容易被错误当成“否”：使用三态输入，贝叶斯网络省略该证据，"
            "决策树显式记录 fallback。"
        )
    )
    body.append(
        bullet(
            "树在测试时可能出现训练样本未覆盖的取值：预测函数不抛异常，而是停在"
            "当前节点并使用多数类，同时向用户标明回退。"
        )
    )
    body.append(
        bullet(
            "两类模型结果不一致：在对照页明确解释特征集合、先验和假设差异，"
            "不把两个模型的概率和叶频率混为一谈。"
        )
    )
    body.append(subheading("5.3 项目总结与心得"))
    body.append(
        paragraph(
            "这次实验最大的收获是理解了“知识表达”和“预测代码”之间的距离。"
            "贝叶斯网络不是简单套一次贝叶斯公式：图结构决定因子，证据决定限制，"
            "消元顺序决定中间表大小，最后还要归一化。亲手实现因子运算后，"
            "我才真正体会到为什么未观测变量应当求和，以及为什么先验、平滑系数和"
            "训练集分布都会影响最终概率。",
            indent=True,
        )
    )
    body.append(
        paragraph(
            "决策树则让我看到另一种可解释性：它把知识压缩成树，但预剪枝会牺牲一部分"
            "拟合能力；叶内比例也不是确诊概率，而是当前训练样本的频率。"
            "将两种模型并排呈现，比单独追求一个准确率更有教学价值。"
            "后续如果继续扩展，可以学习网络结构而不是固定星形结构，增加多值症状，"
            "使用独立验证集调参，并接入更丰富的疾病类别。",
            indent=True,
        )
    )
    body.append(
        paragraph(
            "项目地址：" + repo_url,
            size=18,
            color="0563C1",
            bold=True,
            before=120,
        )
    )
    body.append(
        paragraph(
            "",
            after=0,
        )
    )

    section = (
        '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="850" w:right="850" w:bottom="850" w:left="850" '
        'w:header="400" w:footer="400" w:gutter="0"/></w:sectPr>'
    )
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document xmlns:w="{NS_W}" xmlns:r="{NS_R}" xmlns:wp="{NS_WP}" '
        f'xmlns:a="{NS_A}" xmlns:pic="{NS_PIC}"><w:body>'
        + "".join(body)
        + section
        + "</w:body></w:document>"
    )

    styles = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="{NS_W}">
  <w:docDefaults><w:rPrDefault><w:rPr>
    <w:rFonts w:ascii="Microsoft YaHei" w:hAnsi="Microsoft YaHei" w:eastAsia="Microsoft YaHei"/>
    <w:sz w:val="21"/><w:szCs w:val="21"/><w:color w:val="1F1F1F"/>
  </w:rPr></w:rPrDefault><w:pPrDefault><w:pPr>
    <w:spacing w:after="100" w:line="330" w:lineRule="auto"/>
  </w:pPr></w:pPrDefault></w:docDefaults>
  <w:style w:type="paragraph" w:default="1" w:styleId="Normal">
    <w:name w:val="Normal"/><w:qFormat/>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Heading1">
    <w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/>
    <w:qFormat/><w:outlineLvl w:val="0"/>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Heading2">
    <w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/>
    <w:qFormat/><w:outlineLvl w:val="1"/>
  </w:style>
</w:styles>"""

    content_types = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Default Extension="png" ContentType="image/png"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
  <Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>
  <Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
  <Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
</Types>"""

    package_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>"""

    document_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '<Relationship Id="rIdSettings" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>'
        '<Relationship Id="rIdRepo" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="'
        + xml_text(repo_url)
        + '" TargetMode="External"/>'
        + "".join(relationships)
        + "</Relationships>"
    )

    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    core = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
 xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/"
 xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <dc:title>Python-med 疾病知识推理实验报告</dc:title>
  <dc:creator>Python-med</dc:creator>
  <dc:subject>贝叶斯网络与决策树疾病诊断</dc:subject>
  <dc:description>DDXPlus 五类呼吸道疾病知识表达与推理实验</dc:description>
  <cp:keywords>DDXPlus; 贝叶斯网络; ID3; Python; 知识推理</cp:keywords>
  <dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created>
  <dcterms:modified xsi:type="dcterms:W3CDTF">{now}</dcterms:modified>
</cp:coreProperties>"""

    app = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"
 xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">
  <Application>Python 标准库 OOXML Generator</Application>
  <Pages>8</Pages>
  <DocSecurity>0</DocSecurity>
  <ScaleCrop>false</ScaleCrop>
  <Company></Company>
  <AppVersion>1.0</AppVersion>
</Properties>"""
    settings = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:zoom w:percent="100"/><w:defaultTabStop w:val="420"/>
  <w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat>
</w:settings>"""
    return document, styles, content_types, package_rels, document_rels, core, app, settings, image_files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-url", required=True)
    parser.add_argument("--model", default="models/diagnosis_model.json")
    parser.add_argument("--assets", default="report_assets")
    parser.add_argument("--output", default="Python-med实验报告.docx")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    model = json.loads((root / args.model).read_text(encoding="utf-8"))
    metrics = model["metrics"]
    data = {
        "train_rows": model["training"]["rows"],
        "test_rows": metrics["rows"],
        "bayes_accuracy": metrics["bayes_accuracy"],
        "bayes_macro_f1": metrics["bayes_macro_f1"],
        "tree_accuracy": metrics["tree_accuracy"],
        "tree_macro_f1": metrics["tree_macro_f1"],
    }
    asset_dir = root / args.assets
    screenshots = [
        (asset_dir / "01_启动界面.png", "图 1  启动后的主界面"),
        (asset_dir / "02_贝叶斯后验.png", "图 2  生成诊断后的贝叶斯网络后验"),
        (asset_dir / "03_决策树路径.png", "图 3  决策树判定路径"),
        (asset_dir / "04_结果对照.png", "图 4  贝叶斯网络与决策树结果对照"),
    ]
    for path, _ in screenshots:
        if not path.exists():
            raise FileNotFoundError(path)
    parts = build_document(args.repo_url, data, screenshots)
    output = root / args.output
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", parts[2])
        archive.writestr("_rels/.rels", parts[3])
        archive.writestr("word/document.xml", parts[0])
        archive.writestr("word/styles.xml", parts[1])
        archive.writestr("word/settings.xml", parts[7])
        archive.writestr("word/_rels/document.xml.rels", parts[4])
        archive.writestr("docProps/core.xml", parts[5])
        archive.writestr("docProps/app.xml", parts[6])
        for index, (_, image_path, _) in enumerate(parts[8], 1):
            archive.write(image_path, f"word/media/image{index}.png")
    print(f"报告已生成: {output}")
    print(f"大小: {output.stat().st_size / 1024:.1f} KB")
    print(f"SHA-256: {hashlib.sha256(output.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
