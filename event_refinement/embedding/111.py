import json

# 创建 JSONDecoder 实例
decoder = json.JSONDecoder()

data = "{\"fuck_you\":\"sfdf\""
# 使用 raw_decode 解码
obj, index = decoder.raw_decode(data)

print(obj, index)