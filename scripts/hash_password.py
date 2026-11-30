# scripts/hash_password.py
import getpass
from pwdlib import PasswordHash

password_hasher = PasswordHash.recommended()  # Uses Argon2id by default

plain_password = getpass.getpass("Enter admin password: ")
password_hash = password_hasher.hash(plain_password)

print(password_hash)