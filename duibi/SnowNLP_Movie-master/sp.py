def separate_sentences(input_file, pos_output_file, neg_output_file):
    """
    将输入文件中标记为 '1' 和 '0' 的句子分离到两个文件中。
    1 表示正面语句，0 表示负面语句。
    
    Args:
        input_file (str): 输入的 txt 文件路径。
        pos_output_file (str): 输出的正面语句文件路径。
        neg_output_file (str): 输出的负面语句文件路径。
    """
    try:
        with open(input_file, 'r', encoding='utf-8') as infile, \
             open(pos_output_file, 'w', encoding='utf-8') as pos_outfile, \
             open(neg_output_file, 'w', encoding='utf-8') as neg_outfile:

            for line in infile:
                stripped_line = line.strip()
                
                if not stripped_line:  # 跳过空行
                    continue
                    
                # 按空格分割，第一个元素是标签（0或1）
                parts = stripped_line.split(maxsplit=1)
                
                if len(parts) < 2:  # 如果行格式不正确，跳过
                    continue
                    
                label = parts[0]
                content = parts[1]
                
                if label == '1':
                    pos_outfile.write(content + '\n')
                elif label == '0':
                    neg_outfile.write(content + '\n')

        print(f"分离完成！")
        print(f"正面语句已保存到 '{pos_output_file}'")
        print(f"负面语句已保存到 '{neg_output_file}'")

    except FileNotFoundError:
        print(f"错误：找不到输入文件 '{input_file}'。")
    except Exception as e:
        print(f"发生错误: {e}")


# --- 主程序 ---
if __name__ == "__main__":
    input_filename = "D:\\CODE\\duibi\\SnowNLP_Movie-master\\test.txt"
    pos_output_filename = "pos_sentences.txt"
    neg_output_filename = "neg_sentences.txt"
    
    separate_sentences(input_filename, pos_output_filename, neg_output_filename)