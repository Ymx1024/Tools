import base64
import hmac
import hashlib
import json
import datetime
import uuid

# ================= 请在这里填你的密钥 =================
ACCESS_KEY_ID = ""          # 填你的 AccessKey ID
ACCESS_KEY_SECRET = ""      # 填你的 AccessKey Secret
# ====================================================

BUCKET = ""
ENDPOINT = "oss-cn-hangzhou.aliyuncs.com"
UPLOAD_DIR = "tmp/"
EXPIRE_SECONDS = 3600

OSS_HOST = f"https://{BUCKET}.{ENDPOINT}"

def generate_expiration(seconds):
    expire = datetime.datetime.utcnow() + datetime.timedelta(seconds=seconds)
    return expire.strftime('%Y-%m-%dT%H:%M:%S.000Z')

def generate_policy_and_signature():
    expiration = generate_expiration(EXPIRE_SECONDS)
    policy_dict = {
        "expiration": expiration,
        "conditions": [
            {"bucket": BUCKET},
            {"success_action_status": "200"},
            ["starts-with", "$key", UPLOAD_DIR]
        ]
    }
    policy_json = json.dumps(policy_dict)
    policy_b64 = base64.b64encode(policy_json.encode()).decode()

    signature = base64.b64encode(
        hmac.new(ACCESS_KEY_SECRET.encode(), policy_b64.encode(), hashlib.sha1).digest()
    ).decode()

    return policy_b64, signature

async def upload_base64_to_oss(base64_data: str):
    object_key = UPLOAD_DIR + uuid.uuid4().hex + ".jpg"
    policy_b64, signature = generate_policy_and_signature()

    # 处理 base64
    raw = base64_data.split(",", 1)[-1] if "," in base64_data else base64_data
    file_bytes = base64.b64decode(raw)

    # 手动构造 multipart/form-data（全程只用 bytes）
    boundary = ("----Boundary" + uuid.uuid4().hex).encode()
    CRLF = b"\r\n"

    parts = []

    def add_field(name: str, value: str):
        parts.extend([
            b"--" + boundary + CRLF,
            f'Content-Disposition: form-data; name="{name}"'.encode() + CRLF + CRLF,
            value.encode() + CRLF
        ])

    add_field("key", object_key)
    add_field("OSSAccessKeyId", ACCESS_KEY_ID)
    add_field("policy", policy_b64)
    add_field("Signature", signature)
    add_field("success_action_status", "200")

    # file 字段
    parts.extend([
        b"--" + boundary + CRLF,
        f'Content-Disposition: form-data; name="file"; filename="{object_key}"'.encode() + CRLF,
        b"Content-Type: image/jpeg" + CRLF + CRLF,
        file_bytes + CRLF,
        b"--" + boundary + b"--" + CRLF
    ])

    body = b"".join(parts)
    headers = {
        "Content-Type": f"multipart/form-data; boundary={boundary.decode()}",
        "Content-Length": str(len(body))
    }

    # 使用标准库 urllib 发送（沙盒最保险）
    import urllib.request
    req = urllib.request.Request(
        url=OSS_HOST,
        data=body,
        headers=headers,
        method="POST"
    )

    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            resp_text = r.read().decode("utf-8", errors="ignore")
            status = r.status
    except Exception as e:
        return {"error": str(e)}

    return {
        "fileUrl": f"{OSS_HOST}/{object_key}",
        "objectKey": object_key,
        "httpStatus": status,
        "uploadResult": status in (200, 204),
        "uploadTime": datetime.datetime.utcnow().isoformat() + "Z",
        "ossResponse": {
            "requestText": resp_text
        }
    }

# ================= 沙盒固定入口（不要动）==================
class Args:
    def __init__(self, p):
        self.params = p

async def main(args):
    file_base64 = args.params.get("file_base64", "")
    if not file_base64:
        return {"error": "需要 file_base64 参数"}
    return await upload_base64_to_oss(file_base64)
