"""주간 업데이트 도우미: 매주 쓰는 셸 작업을 명령 하나로 묶어 권한 요청 횟수를 줄임.

  py -I -X utf8 <저장소>/tools/weekly.py fetch            저장소·genshin-db 새로 받기 + GamsGo 표·Enka 아이콘 목록 요약
  py -I -X utf8 <저장소>/tools/weekly.py build [dex] [cmix] [wfit]   도감·계수·무기 점수 자료 다시 만들기
  py -I -X utf8 <저장소>/tools/weekly.py bump             모든 html ?v= 와 sw.js CACHE 를 오늘 날짜로
  py -I -X utf8 <저장소>/tools/weekly.py publish "요약"   커밋·푸시(거절 시 rebase 후 재시도)·Pages 빌드 대기

작업 폴더: C:/Users/black/AppData/Local/Temp/gpu (저장소), .../gdb (genshin-db), .../gpu-web (받은 웹 자료)
"""
import datetime, json, os, re, shutil, subprocess, sys, time, urllib.request

TMP = 'C:/Users/black/AppData/Local/Temp'
REPO = f'{TMP}/gpu'
GDB = f'{TMP}/gdb'
WEB = f'{TMP}/gpu-web'
SLUG = 'ts26072-ui/Genshin'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'
GAMSGO = 'https://www.gamsgo.com/ko/blog/%EC%9B%90%EC%8B%A0-%ED%8B%B0%EC%96%B4%ED%91%9C'
CO = 'Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>'


def run(cmd, cwd=None, check=True):
    print('$', ' '.join(cmd), flush=True)
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    out = (r.stdout + r.stderr).strip()
    if out:
        print(out[-3000:])
    if check and r.returncode:
        sys.exit(f'실패({r.returncode}): {" ".join(cmd)}')
    return r


def get(url, path=None):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'ko-KR,ko;q=0.9'})
    data = urllib.request.urlopen(req, timeout=60).read()
    if path:
        with open(path, 'wb') as f:
            f.write(data)
    return data


def rmtree(p):
    if os.path.exists(p):
        shutil.rmtree(p, onerror=lambda f, x, e: (os.chmod(x, 0o700), f(x)))


def strip(s):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', s)).strip()


def gamsgo():
    html = get(GAMSGO, f'{WEB}/gamsgo.html').decode('utf-8', 'replace')
    m = re.search(r'(\d+\.\d+)\s*(?:버전|ver)', html)
    dates = re.findall(r'20\d\d[-./]\d{1,2}[-./]\d{1,2}', html)
    tables = re.findall(r'<table.*?</table>', html, re.S)
    res = []
    for t in tables[:3]:
        rows, grade = [], None
        for tr in re.findall(r'<tr.*?</tr>', t, re.S):
            cells = re.findall(r'<t[dh]([^>]*)>(.*?)</t[dh]>', tr, re.S)
            if not cells:
                continue
            first = strip(cells[0][1])
            if re.fullmatch(r'SS|S|A\+|A|B|C|D', first):
                grade, cells = first, cells[1:]
            if not grade:
                continue
            cols = [re.findall(r'<strong>(.*?)</strong>', c[1], re.S) for c in cells[:3]]
            rows.append({'g': grade, 'cols': [[strip(x) for x in col] for col in cols]})
        res.append(rows)
    out = {'version_guess': m.group(1) if m else None, 'dates': sorted(set(dates))[-5:], 'tables': res}
    with open(f'{WEB}/gamsgo.json', 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f'GamsGo: 버전 추정 {out["version_guess"]}, 글 속 날짜 {out["dates"]}, 표 {len(tables)}개 → {WEB}/gamsgo.json')
    for i, rows in enumerate(res):
        print(f'  표{i + 1}: ' + ' | '.join(f'{r["g"]}: ' + ' / '.join(','.join(c) or '-' for c in r['cols']) for r in rows))


def fetch():
    os.makedirs(WEB, exist_ok=True)
    rmtree(REPO)
    r = run(['gh', 'auth', 'status'], check=False)
    if r.returncode:
        sys.exit('gh auth login 필요')
    run(['gh', 'repo', 'clone', SLUG, REPO, '--', '-q'])
    run(['git', 'log', '--oneline', '-5'], cwd=REPO)
    cj = open(f'{REPO}/chars.js', encoding='utf-8').read()
    print('chars.js', (re.search(r'const GG_NOW = .*', cj) or [''])[0])
    try:
        gamsgo()
    except Exception as e:
        print('GamsGo 받기 실패:', e)
    rmtree(GDB)
    run(['git', 'clone', '-q', '--depth', '1', '--filter=blob:none', '--sparse', 'https://github.com/theBowja/genshin-db.git', GDB])
    run(['git', '-C', GDB, 'sparse-checkout', 'set'] + [f'src/data/{p}' for p in
        ['Korean/characters', 'Korean/talents', 'Korean/constellations', 'Korean/weapons', 'Korean/artifacts', 'image', 'stats', 'curve']])
    run(['git', '-C', GDB, 'log', '-1', '--format=genshin-db 마지막 커밋: %ci %s'])
    for name in ['avatars.json', 'locs.json']:
        try:
            get(f'https://raw.githubusercontent.com/EnkaNetwork/API-docs/master/store/gi/{name}', f'{WEB}/{name}')
            print('Enka', name, '받음 →', f'{WEB}/{name}')
        except Exception as e:
            print('Enka', name, '실패:', e)
    print('완료. 저장소:', REPO)


def build(parts):
    parts = parts or ['dex']
    py = [sys.executable, '-I', '-X', 'utf8']
    if 'cmix' in parts:
        run(py + ['tools/build_cmix.py', GDB], cwd=REPO)
    if 'dex' in parts:
        run(py + ['tools/build_dex.py', GDB, 'chars.js', 'dex'], cwd=REPO)
    if 'wfit' in parts or 'cmix' in parts:
        run(py + ['tools/build_wfit.py', '.'], cwd=REPO)
    run(['git', 'status', '--short'], cwd=REPO)


def bump():
    os.chdir(REPO)
    sw = open('sw.js', encoding='utf-8').read()
    old = re.search(r"CACHE = 'gp-([^']+)'", sw).group(1)
    day = datetime.date.today().strftime('%Y%m%d')
    new = day
    if old.startswith(day):
        suf = old[len(day):]
        new = day + (chr(ord(suf) + 1) if suf else 'b')
    n = 0
    for fn in os.listdir('.'):
        if fn.endswith('.html'):
            s = open(fn, encoding='utf-8').read()
            t = s.replace(f'?v={old}', f'?v={new}')
            if t != s:
                n += 1
                open(fn, 'w', encoding='utf-8', newline='').write(t)
    open('sw.js', 'w', encoding='utf-8', newline='').write(sw.replace(f"gp-{old}", f"gp-{new}"))
    print(f'캐시 {old} → {new} (html {n}개 + sw.js)')


def publish(msg):
    os.chdir(REPO)
    run(['git', 'add', '-A'])
    if not run(['git', 'status', '--porcelain']).stdout.strip():
        print('바뀐 것 없음 — 커밋 안 함')
        return
    run(['git', 'commit', '-q', '-m', f'{msg}\n\n{CO}'])
    if run(['git', 'push', '-q', 'origin', 'main'], check=False).returncode:
        r = run(['git', 'pull', '--rebase', '-q', 'origin', 'main'], check=False)
        if r.returncode:
            run(['git', 'status', '--short'], check=False)
            sys.exit('rebase 충돌: 충돌 파일을 양쪽 변경 모두 살려 고친 뒤 `git -C <저장소> add -A && git -C <저장소> rebase --continue` 후 publish 다시 실행')
        run(['git', 'push', '-q', 'origin', 'main'])
    sha = run(['git', 'rev-parse', 'HEAD']).stdout.strip()
    print('푸시됨', sha[:7])
    for _ in range(40):
        r = run(['gh', 'api', f'repos/{SLUG}/pages/builds/latest', '--jq', '.status + " " + .commit'], check=False)
        st = r.stdout.strip().split()
        if len(st) == 2 and st[1] == sha and st[0] in ('built', 'errored'):
            print('Pages:', st[0])
            return
        time.sleep(15)
    print('Pages: 10분 안에 끝나지 않음(나중에 확인)')


if __name__ == '__main__':
    a = sys.argv[1:] or ['help']
    if a[0] == 'fetch':
        fetch()
    elif a[0] == 'build':
        build(a[1:])
    elif a[0] == 'bump':
        bump()
    elif a[0] == 'publish' and len(a) > 1:
        publish(a[1])
    else:
        print(__doc__)
