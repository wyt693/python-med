# DDXPlus 疾病知识推理系统

GitHub 仓库：https://github.com/wyt693/python-med

实验报告：`Python-med实验报告.docx`

这是一个只依赖 Python 标准库的疾病诊断实验系统。它对应课程第 4 章
“知识表达与推理”中的两条路线：

- 贝叶斯网络：疾病节点连接 16 个症状/风险因素节点，从训练计数估计 CPT，
  用变量消元计算 `P(疾病 | 证据)`。
- ID3 决策树：用信息增益选择特征，使用最大深度和最小叶样本数预剪枝，
  预测时输出完整判定路径，并可从叶节点导出 IF-THEN 规则。

交互界面使用 Tkinter，不需要安装第三方包，也不需要 API Key。

## 直接运行

Windows 下双击 `run_gui.bat`，或在当前目录执行：

```powershell
python app.py
```

重新使用桌面 `ddxplus-raw` 训练时，也可以直接双击 `train_full.bat`。

浏览器 Playground 是单文件、离线版本，直接双击 `playground.html` 即可运行，
不需要启动本地服务器，也不需要联网。它包含病例选择、三态证据输入、贝叶斯
后验、变量消元记录、决策树路径和结果对照。

界面可把每个症状设为“不知道 / 是 / 否”。“不知道”在贝叶斯网络中是未观测，
推理时会对该变量求和消去；在决策树中若无法继续分支，则停在当前节点并回退
到该节点多数类。

命令行的典型用法：

```powershell
python cli.py predict --case-id raw-test-1 --gold
python cli.py predict --evidence E_201=1 E_79=0 E_123=0 --age 35 --sex M
python cli.py predict --evidence E_201=1 --json
python cli.py rules
```

## 重新训练

使用课程 `ddxplus.js`：

```powershell
python cli.py train --data data\ddxplus.js --output models\diagnosis_model.json
```

使用桌面完整 DDXPlus 原始数据：

```powershell
python cli.py train --data C:\Users\Asus\Desktop\ddxplus-raw `
  --output models\diagnosis_model.json --max-depth 6 --min-leaf 20
```

原始 `train.csv` 会流式读取，不加载无关疾病，也不修改原文件。程序从五类疾病
中收集样本，并按课程约定解析 16 个二值证据代码。随后一次性读取同目录的
`test.csv` 做留出评估。

项目已附带用完整原始数据训练好的 `models/diagnosis_model.json`。最终训练使用
169,544 条五类病例，官方测试集的 21,844 条五类病例全部留出评估：

- 贝叶斯网络 Top-1 准确率：98.62%，宏平均 F1：98.57%。
- 预剪枝决策树准确率：93.90%。

## 核心代码

- `medcore/data.py`：`ddxplus.js` 与原始 CSV 两种数据适配器。
- `medcore/bayes.py`：CPT 估计、因子限制/相乘/求和消元、后验归一化。
- `medcore/tree.py`：熵、信息增益、ID3 建树、未知值回退与规则提取。
- `medcore/model.py`：训练、评估、JSON 模型保存和加载。
- `app.py`：Tkinter 交互诊断界面。
- `playground.html`：内嵌模型的单文件浏览器版交互界面。
- `cli.py`：训练、预测、规则导出命令。
- `tests/test_medcore.py`：课程数据契约、后验归一化、树检查点与端到端评估。

## 验证

```powershell
python -m unittest discover -s tests -v
```

课程检查点的默认树结果应为 17 个节点、9 个叶、深度 4；在
`ddxplus.js` 的 1,000 个测试病例上，贝叶斯网络目标准确率约为 97.8%，
预剪枝树约为 85.8%。

## 数据边界

- 课程子集只有五类疾病，不能代表全部 DDXPlus 的 49 类疾病。
- 训练数据是合成的，不能把模型概率解释为真实人群发病率或临床确诊概率。
- 特征预先是课程选定的 16 项，星形贝叶斯结构也是预先设定的；本实验主要学习
  CPT 估计和推理，不学习网络结构。
- 本系统仅用于教学，不构成任何形式的医疗建议或临床决策依据。
