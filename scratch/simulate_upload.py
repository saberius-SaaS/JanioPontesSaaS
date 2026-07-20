import sys
import os
import asyncio

sys.path.append(os.getcwd())
from app.core.storage_service import storage_service

class DummyFile:
    def __init__(self, filename, content):
        self.filename = filename
        self.content = content
        self.content_type = "text/plain"
        
    async def read(self):
        return self.content

async def main():
    file = DummyFile("test.txt", b"Hello World")
    result = await storage_service.upload_file(file, cliente_nome="TESTE")
    print("RESULT:", result)

if __name__ == "__main__":
    asyncio.run(main())
