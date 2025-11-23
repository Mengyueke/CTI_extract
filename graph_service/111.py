import evaluate

# ---------- 加载本地指标 ----------
rouge = evaluate.load("/data1/mengyueke/evaluate-0.4.6/metrics/rouge")
meteor = evaluate.load("/data1/mengyueke/evaluate-0.4.6/metrics/meteor")
bertscore = evaluate.load("/data1/mengyueke/evaluate-0.4.6/metrics/bertscore")

# ---------- 测试输入 ----------
predictions = ["The cat is on the mat."]
references = ["The cat sits on the mat."]

# ---------- 计算 ROUGE ----------
rouge_result = rouge.compute(predictions=predictions, references=references)
print("ROUGE:", rouge_result)

# ---------- 计算 METEOR ----------
meteor_result = meteor.compute(predictions=predictions, references=references)
print("METEOR:", meteor_result)

# ---------- 计算 BERTScore ----------
# 注意 BERTScore 需要缓存模型在本地，如果没下载会尝试联网
bertscore_result = bertscore.compute(predictions=predictions, references=references, lang="en")
print("BERTScore:", bertscore_result)
