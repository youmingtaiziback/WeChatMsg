import hashlib
import hmac
import os
from typing import Union, List

from Cryptodome.Cipher import AES

from app.log import log

# from Crypto.Cipher import AES # 如果上面的导入失败，可以尝试使用这个

SQLITE_FILE_HEADER = "SQLite format 3\x00"  # SQLite文件头

KEY_SIZE = 32
DEFAULT_PAGESIZE = 4096
DEFAULT_ITER = 64000


def _derive_sqlcipher_key(password: bytes, salt: bytes, *, kdf_algorithm: str, kdf_iter: int):
    if kdf_algorithm == "raw":
        return password
    return hashlib.pbkdf2_hmac(kdf_algorithm, password, salt, kdf_iter, KEY_SIZE)


def _verify_page_hmac(page: bytes, salt: bytes, byte_key: bytes, *, hmac_algorithm: str, hmac_iter: int,
                      reserve_size: int, page_no: int) -> bool:
    if hmac_algorithm == "sha1":
        mac_salt = bytes([(salt[i] ^ 58) for i in range(16)])
        mac_key = hashlib.pbkdf2_hmac("sha1", byte_key, mac_salt, hmac_iter, KEY_SIZE)
        digest_size = hashlib.sha1().digest_size
        hash_mac = hmac.new(mac_key, page[:-reserve_size], hashlib.sha1)
    else:
        mac_salt = bytes([(salt[i] ^ 58) for i in range(16)])
        mac_key = hashlib.pbkdf2_hmac("sha512", byte_key, mac_salt, hmac_iter, KEY_SIZE)
        digest_size = hashlib.sha512().digest_size
        hash_mac = hmac.new(mac_key, page[:-reserve_size], hashlib.sha512)
    hash_mac.update(page_no.to_bytes(4, byteorder="little"))
    hmac_start = len(page) - reserve_size + 16
    return hmac.compare_digest(hash_mac.digest(), page[hmac_start:hmac_start + digest_size])


def _decrypt_pages(blist: bytes, byte_key: bytes, *, reserve_size: int) -> bytes:
    first = blist[16:DEFAULT_PAGESIZE]
    pages = [first] + [blist[i:i + DEFAULT_PAGESIZE] for i in range(DEFAULT_PAGESIZE, len(blist), DEFAULT_PAGESIZE)]
    decrypted_pages = [SQLITE_FILE_HEADER.encode()]
    first_payload_size = DEFAULT_PAGESIZE - 16 - reserve_size
    for index, page in enumerate(pages):
        if len(page) < reserve_size + 16:
            decrypted_pages.append(page)
            continue
        iv = page[-reserve_size:-reserve_size + 16]
        payload = page[:first_payload_size] if index == 0 else page[:-reserve_size]
        cipher = AES.new(byte_key, AES.MODE_CBC, iv)
        decrypted_pages.append(cipher.decrypt(payload))
        decrypted_pages.append(page[-reserve_size:])
    return b"".join(decrypted_pages)


# 通过密钥解密数据库。兼容旧版 PC SQLCipher 3 和微信 4.x 常见 SQLCipher 4 参数。
@log
def decrypt(key: str, db_path, out_path):
    if not os.path.exists(db_path):
        return f"[-] db_path:'{db_path}' File not found!"
    if not os.path.exists(os.path.dirname(out_path)):
        return f"[-] out_path:'{out_path}' File not found!"
    if not isinstance(key, str):
        return f"[-] key:'{key}' Error!"
    normalized_key = key.strip().lower()
    if normalized_key.startswith("x'") and normalized_key.endswith("'"):
        normalized_key = normalized_key[2:-1]
    if len(normalized_key) not in (64, 96):
        return f"[-] key:'{key}' Error!"
    password = bytes.fromhex(normalized_key[:64])
    with open(db_path, "rb") as file:
        blist = file.read()

    if blist.startswith(SQLITE_FILE_HEADER.encode()):
        with open(out_path, "wb") as deFile:
            deFile.write(blist)
        return [True, db_path, out_path, key, "plain"]

    salt = blist[:16]
    first = blist[16:DEFAULT_PAGESIZE]
    candidates = [
        {"name": "sqlcipher3", "kdf_algorithm": "sha1", "kdf_iter": DEFAULT_ITER, "hmac_algorithm": "sha1", "hmac_iter": 2, "reserve_size": 48},
        {"name": "sqlcipher4", "kdf_algorithm": "sha512", "kdf_iter": 256000, "hmac_algorithm": "sha512", "hmac_iter": 2, "reserve_size": 80},
        {"name": "sqlcipher4-raw", "kdf_algorithm": "raw", "kdf_iter": 1, "hmac_algorithm": "sha512", "hmac_iter": 2, "reserve_size": 80},
    ]

    for candidate in candidates:
        try:
            byte_key = _derive_sqlcipher_key(
                password,
                salt,
                kdf_algorithm=candidate["kdf_algorithm"],
                kdf_iter=candidate["kdf_iter"],
            )
            if not _verify_page_hmac(
                first,
                salt,
                byte_key,
                hmac_algorithm=candidate["hmac_algorithm"],
                hmac_iter=candidate["hmac_iter"],
                reserve_size=candidate["reserve_size"],
                page_no=1,
            ):
                continue
            with open(out_path, "wb") as deFile:
                deFile.write(_decrypt_pages(blist, byte_key, reserve_size=candidate["reserve_size"]))
            return [True, db_path, out_path, key, candidate["name"]]
        except Exception:
            continue

    return f"[-] Password Error! (key:'{key}'; db_path:'{db_path}'; out_path:'{out_path}' )"


@log
def batch_decrypt(key: str, db_path: Union[str, List[str]], out_path: str):
    if not isinstance(key, str) or not isinstance(out_path, str) or not os.path.exists(out_path) or len(key) != 64:
        return f"[-] (key:'{key}' or out_path:'{out_path}') Error!"

    process_list = []

    if isinstance(db_path, str):
        if not os.path.exists(db_path):
            return f"[-] db_path:'{db_path}' not found!"

        if os.path.isfile(db_path):
            inpath = db_path
            outpath = os.path.join(out_path, 'de_' + os.path.basename(db_path))
            process_list.append([key, inpath, outpath])

        elif os.path.isdir(db_path):
            for root, dirs, files in os.walk(db_path):
                for file in files:
                    inpath = os.path.join(root, file)
                    rel = os.path.relpath(root, db_path)
                    outpath = os.path.join(out_path, rel, 'de_' + file)

                    if not os.path.exists(os.path.dirname(outpath)):
                        os.makedirs(os.path.dirname(outpath))
                    process_list.append([key, inpath, outpath])
        else:
            return f"[-] db_path:'{db_path}' Error "
    elif isinstance(db_path, list):
        rt_path = os.path.commonprefix(db_path)
        if not os.path.exists(rt_path):
            rt_path = os.path.dirname(rt_path)

        for inpath in db_path:
            if not os.path.exists(inpath):
                return f"[-] db_path:'{db_path}' not found!"

            inpath = os.path.normpath(inpath)
            rel = os.path.relpath(os.path.dirname(inpath), rt_path)
            outpath = os.path.join(out_path, rel, 'de_' + os.path.basename(inpath))
            if not os.path.exists(os.path.dirname(outpath)):
                os.makedirs(os.path.dirname(outpath))
            process_list.append([key, inpath, outpath])
    else:
        return f"[-] db_path:'{db_path}' Error "

    result = []
    for i in process_list:
        result.append(decrypt(*i))  # 解密

    # 删除空文件夹
    for root, dirs, files in os.walk(out_path, topdown=False):
        for dir in dirs:
            if not os.listdir(os.path.join(root, dir)):
                os.rmdir(os.path.join(root, dir))
    return result


if __name__ == '__main__':
    # 调用 decrypt 函数，并传入参数
    key = "2aafab10af7940328bb92ac9d2a8ab5fc07a685646b14f2e9ae6948a7060c0fc"
    db_path = "E:\86390\Documents\WeChat Files\wxid_27hqbq7vx5hf22\FileStorage\CustomEmotion\\71\\71CE49ED3CE9E57E43E07F802983BF45"
    out_path = "./test/1.png"
    print(decrypt(key, db_path, out_path))
