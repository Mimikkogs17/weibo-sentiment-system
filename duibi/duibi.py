import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
import numpy as np

# 定义各个模型的结果
models = [
    {
        'Model': 'bert-base-chinese',
        "Data Size": 5085,
        'Accuracy': 0.9971,
        'Macro Precision': 0.9985,
        'Macro Recall': 0.9784,
        'Macro F1-score': 0.9880,
        'Pos F1': 0.9977,
        'Neg F1': 1.0000,
        'Neu F1': 0.9664,
    },
    {
        'Model': 'textcnn',
        "Data Size": 5085,
        'Accuracy': 0.6324,
        'Macro Precision': 0.5441,
        'Macro Recall': 0.3339,
        'Macro F1-score': 0.2594,
        'Pos F1': 0.7747,
        'Neg F1': 0.0037,
        'Neu F1': 0.0000,
    },
    {
        'Model': 'SnowNLP-2',
        "Data Size": 4854,
        'Accuracy': 0.9883,
        'Macro Precision': 0.9851,
        'Macro Recall': 0.9889,
        'Macro F1-score': 0.9869,
        'Pos F1': 0.9911,
        'Neg F1': 0.9828,
        'Neu F1': None,  # 数据缺失
    },
    {
        'Model': 'SnowNLP-3',
        "Data Size": 5085,
        'Accuracy': 0.0453,
        'Macro Precision': 0.0151,
        'Macro Recall': 0.3333,
        'Macro F1-score': 0.0289,
        'Pos F1': 0.0000,
        'Neg F1': 0.0000,
        'Neu F1': 0.0866,
    }
]

# 转换为 DataFrame
df = pd.DataFrame(models)

# --- 创建图表 ---
fig, ax = plt.subplots(figsize=(14, 8))
ax.axis('tight')
ax.axis('off')

# 将 DataFrame 转换为表格
table = ax.table(cellText=df.values, colLabels=df.columns, cellLoc='center', loc='center')

# 设置表格样式
table.auto_set_font_size(False)  # 关闭自动字体大小
table.set_fontsize(9)            # 设置字体大小
table.scale(1.2, 2)              # 调整表格的宽度和高度比例

# 设置表头颜色
for i in range(len(df.columns)):
    table[(0, i)].set_facecolor('#40466e')
    table[(0, i)].set_text_props(weight='bold', color='w')

# 设置奇偶行颜色以提高可读性
colors = ['#f1f1f2', '#ffffff']
for i in range(1, len(df) + 1):
    for j in range(len(df.columns)):
        table[(i, j)].set_facecolor(colors[(i - 1) % 2])

# 添加标题
plt.title('Model Performance Comparison', fontsize=16, weight='bold', pad=20)

# 调整布局
plt.tight_layout()

# 保存为 PNG 文件
output_filename = 'model_comparison_table.png'
plt.savefig(output_filename, dpi=300, bbox_inches='tight', facecolor='white')
plt.show()

print(f"\n表格已成功保存为 '{output_filename}'")