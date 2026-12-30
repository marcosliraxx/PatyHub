"""Bounded read-only storage metadata and duplicate detection, local workspace only.

No network, writes, deletion, or raw file content in the result. The existing
workspace path checks also exclude credentials, links and protected names.
"""
from __future__ import annotations

import hashlib
import heapq
import os
import stat
import threading
import time
from collections import defaultdict
from pathlib import Path

from .actions import ActionError, resolve_workspace_path, validate_workspace
from .store import StoreError

MAX_ENTRIES = 6000
MAX_FILES = 2500
MAX_SECONDS = 8.0
MAX_HASH_BYTES = 64 * 1024 * 1024
MAX_HASH_FILE_BYTES = 16 * 1024 * 1024
MAX_LARGEST = 25
MAX_GROUPS = 30
MAX_GROUP_FILES = 20
_SCAN = threading.Lock()


def _safe_info(info):
    return not (stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400)


def _same_info(a, b):
    return (a.st_dev, a.st_ino, a.st_size, a.st_mtime_ns) == (b.st_dev, b.st_ino, b.st_size, b.st_mtime_ns)


def _approved_root(store, mission):
    # User-selected mission record, not an unchecked path from the HTTP body.
    if not mission.get('permissions', {}).get('auto_read'):
        raise StoreError('Ative a leitura da pasta desta missão em Permissões antes de analisar.')
    try:
        root = validate_workspace(mission.get('workspace') or '')
        data = Path(store.directory).resolve()
        home = Path.home().resolve()
        install = Path(__file__).resolve().parents[1]
        # This tool deliberately refuses broad roots and the application's own secrets/state.
        forbidden = [data, home, install]
        if os.name == 'nt':
            for var in ('SystemRoot','ProgramFiles','ProgramFiles(x86)','ProgramData'):
                if os.getenv(var): forbidden.append(Path(os.environ[var]).resolve())
        if any(root == p or root in p.parents for p in forbidden):
            raise StoreError('Selecione uma missão em uma pasta de projeto específica.')
        if root.is_relative_to(data) and not (root.is_relative_to(data / 'Workspaces') and root != data / 'Workspaces'):
            raise StoreError('A pasta de dados da Central não pode ser analisada.')
        if root.is_relative_to(install) or any(root.is_relative_to(p) for p in forbidden[3:]):
            raise StoreError('A pasta do programa ou do sistema não pode ser analisada.')
        return root
    except (OSError, ActionError, ValueError) as exc:
        if isinstance(exc, StoreError): raise
        raise StoreError('Pasta da missão indisponível ou bloqueada.') from exc


def projects(store):
    result = []
    for mission in store.all('mission'):
        try:
            root = _approved_root(store, mission)
            result.append({'id':mission['id'], 'title':mission.get('title') or 'Missão', 'workspace':str(root)})
        except StoreError:
            continue
    return result


def inspect_project(store, mission_id, *, duplicates=True):
    if not isinstance(mission_id, str) or len(mission_id) > 100 or not isinstance(duplicates, bool):
        raise StoreError('Selecione uma missão válida.')
    if not _SCAN.acquire(blocking=False):
        raise StoreError('Já existe uma análise de armazenamento em andamento. Aguarde alguns segundos.')
    try:
        root = _approved_root(store, store.get('mission', mission_id))
        def check():
            # Revocation/changed workspace stops the scan. Never trust stale selection.
            if _approved_root(store, store.get('mission', mission_id)) != root:
                raise StoreError('A pasta da missão mudou. Inicie outra análise.')
        return inspect_workspace(root, duplicates=duplicates, check=check)
    finally:
        _SCAN.release()


def inspect_workspace(root, *, duplicates=True, check=lambda:None,
                      max_entries=MAX_ENTRIES, max_files=MAX_FILES, seconds=MAX_SECONDS,
                      hash_budget=MAX_HASH_BYTES, max_hash_file=MAX_HASH_FILE_BYTES):
    root = validate_workspace(root)
    deadline = time.monotonic() + seconds
    reasons = set()
    by_size = defaultdict(list)
    extensions = defaultdict(lambda:[0,0])
    biggest = []
    files = entries = total = excluded = inaccessible = hashed_bytes = 0
    stack = [root]
    last_check = 0.0

    def allowed():
        nonlocal last_check
        current = time.monotonic()
        if current >= deadline:
            reasons.add('tempo')
            return False
        if current - last_check >= .35:
            check()
            last_check = current
        return True

    while stack and allowed():
        folder = stack.pop()
        try:
            # Re-resolve the directory before entering, blocking all reparse ancestors.
            rel = folder.relative_to(root).as_posix()
            folder = resolve_workspace_path(str(root), rel, root_allowed=True)
            info = folder.lstat()
            if not _safe_info(info) or not stat.S_ISDIR(info.st_mode):
                excluded += 1
                continue
            with os.scandir(folder) as listing:
                for item in listing:
                    if not allowed(): break
                    if entries >= max_entries or files >= max_files:
                        reasons.add('limite de itens')
                        break
                    entries += 1
                    try:
                        rel = Path(item.path).relative_to(root).as_posix()
                        path = resolve_workspace_path(str(root), rel)
                        info = path.lstat()
                        if not _safe_info(info):
                            excluded += 1
                            continue
                        if stat.S_ISDIR(info.st_mode):
                            stack.append(path)
                            continue
                        if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
                            excluded += 1
                            continue
                        # Don't hydrate online-only/cloud placeholders.
                        if getattr(info,'st_file_attributes',0) & (0x1000 | 0x400000 | 0x40000):
                            excluded += 1
                            continue
                        files += 1; total += info.st_size
                        ext = (path.suffix.lstrip('.').casefold() or 'sem extensão')[:32]
                        extensions[ext][0] += 1; extensions[ext][1] += info.st_size
                        record=(info.st_size,rel)
                        if len(biggest)<MAX_LARGEST: heapq.heappush(biggest,record)
                        elif record>biggest[0]: heapq.heapreplace(biggest,record)
                        if duplicates and info.st_size>0: by_size[info.st_size].append((rel,info))
                    except ActionError:
                        excluded += 1
                    except (OSError, ValueError):
                        inaccessible += 1
                if reasons & {'tempo','limite de itens'}: break
        except ActionError: excluded += 1
        except (OSError, ValueError): inaccessible += 1

    groups = []
    if duplicates:
        for size, candidates in sorted(by_size.items(), reverse=True):
            if len(candidates)<2: continue
            if not allowed(): break
            if size>max_hash_file:
                reasons.add('arquivos grandes não comparados')
                continue
            matches=defaultdict(list)
            for rel, prior in candidates:
                if not allowed(): break
                if hashed_bytes + size>hash_budget:
                    reasons.add('limite de bytes comparados')
                    continue
                try:
                    path=resolve_workspace_path(str(root),rel)
                    before=path.lstat()
                    if not _safe_info(before) or not _same_info(before,prior) or before.st_nlink!=1:
                        inaccessible += 1; continue
                    # O_NOFOLLOW on POSIX, metadata identity verification on all platforms.
                    fd=os.open(path,os.O_RDONLY|getattr(os,'O_BINARY',0)|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0))
                    with os.fdopen(fd,'rb') as f:
                        opened=os.fstat(f.fileno())
                        if not stat.S_ISREG(opened.st_mode) or not _safe_info(opened) or opened.st_nlink!=1 or not _same_info(opened,before):
                            inaccessible += 1; continue
                        path=resolve_workspace_path(str(root),rel)
                        if not _same_info(path.lstat(),opened):
                            inaccessible += 1; continue
                        h=hashlib.sha256(); left=size
                        while left:
                            if not allowed(): break
                            chunk=f.read(min(256*1024,left))
                            if not chunk: break
                            hashed_bytes+=len(chunk); left-=len(chunk); h.update(chunk)
                        if left or not _same_info(os.fstat(f.fileno()),opened):
                            inaccessible += 1; continue
                        if not _same_info(resolve_workspace_path(str(root),rel).lstat(),opened):
                            inaccessible += 1; continue
                    matches[h.hexdigest()].append(rel)
                except (ActionError,OSError,ValueError): inaccessible += 1
            for paths in matches.values():
                if len(paths)>1:
                    if len(paths)>MAX_GROUP_FILES: reasons.add('limite de exibição de duplicados')
                    groups.append({'bytes':size,'copies_detected':len(paths),'paths':sorted(paths)[:MAX_GROUP_FILES],
                                   'potential_bytes':size*(len(paths)-1)})
    groups.sort(key=lambda g:g['potential_bytes'], reverse=True)
    potential=sum(g['potential_bytes'] for g in groups)
    if len(groups)>MAX_GROUPS: reasons.add('limite de exibição de grupos')
    if inaccessible: reasons.add('itens indisponíveis, alterados ou sem acesso')
    # Exclusions are a deliberate safety boundary, disclosed separately.
    check()
    return {'files':files,'entries':entries,'bytes':total,'excluded':excluded,'unavailable':inaccessible,
            'partial':bool(reasons),'limits':sorted(reasons),'duplicates_requested':duplicates,
            'bytes_compared':hashed_bytes,'potential_bytes':potential,'duplicate_groups_detected':len(groups),
            'extensions':[{'extension':e,'files':n,'bytes':b} for e,(n,b) in sorted(extensions.items(),key=lambda t:-t[1][1])[:20]],
            'largest':[{'path':r,'bytes':b} for b,r in sorted(biggest,reverse=True)],
            'duplicates':groups[:MAX_GROUPS]}
