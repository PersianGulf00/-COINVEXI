import os
import tempfile
from pathlib import Path

MAX_KYC_PHOTO_BYTES=20*1024*1024

def kyc_photo_path(db,request_id):
    root=Path(db.path).resolve().parent/'kyc_documents'
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    try: os.chmod(root,0o700)
    except OSError: pass
    return root/f'kyc_{int(request_id)}.jpg'

def _atomic_write(path,writer):
    fd,tmp=tempfile.mkstemp(prefix=f'.{path.stem}.',suffix='.tmp',dir=str(path.parent))
    try:
        os.fchmod(fd,0o600)
        with os.fdopen(fd,'wb') as stream:
            writer(stream)
            stream.flush(); os.fsync(stream.fileno())
        os.replace(tmp,path)
        try: os.chmod(path,0o600)
        except OSError: pass
    except Exception:
        try: os.close(fd)
        except OSError: pass
        try: os.unlink(tmp)
        except OSError: pass
        raise

def store_photo_bytes(db,request_id,content):
    if not content or len(content)>MAX_KYC_PHOTO_BYTES:
        raise ValueError('KYC image must be between 1 byte and 20 MB')
    path=kyc_photo_path(db,request_id)
    _atomic_write(path,lambda stream:stream.write(content))
    return path

async def store_telegram_photo(bot,db,request_id,file_id):
    path=kyc_photo_path(db,request_id)
    if path.is_file() and path.stat().st_size>0:
        await db.execute('UPDATE kyc_requests SET photo_path=? WHERE id=?',(str(path),request_id))
        return path
    telegram_file=await bot.get_file(file_id)
    if telegram_file.file_size and telegram_file.file_size>MAX_KYC_PHOTO_BYTES:
        raise ValueError('KYC image exceeds 20 MB')
    fd,tmp=tempfile.mkstemp(prefix=f'.{path.stem}.',suffix='.tmp',dir=str(path.parent))
    os.fchmod(fd,0o600); os.close(fd)
    try:
        await bot.download(telegram_file,destination=tmp,timeout=60)
        if not os.path.isfile(tmp) or not 0<os.path.getsize(tmp)<=MAX_KYC_PHOTO_BYTES:
            raise ValueError('Downloaded KYC image has an invalid size')
        os.replace(tmp,path)
        try: os.chmod(path,0o600)
        except OSError: pass
        await db.execute('UPDATE kyc_requests SET photo_path=? WHERE id=?',(str(path),request_id))
        return path
    except Exception:
        try: os.unlink(tmp)
        except OSError: pass
        raise
