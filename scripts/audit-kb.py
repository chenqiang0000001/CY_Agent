"""严格、非破坏性的 YAML/登记表审计。源为本库骨架，不证明需求批准或功能实现。"""
from pathlib import Path
from datetime import date, datetime, timedelta, timezone
import argparse, hashlib, json, re, sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '.local/python-packages'))
import yaml

SYSTEMS = {'AGENT', 'COMMON'}
SOURCE_ID_RE = re.compile(r'SRC-CY-\d{4}')
ID_RE = re.compile(r'(PKG|SRC|OBJ|CLM|REL|REQ|TC|RUN|ISSUE)-(CY|AGENT|COMMON)-\d{4}')
DOMAIN_RE = re.compile(r'(AGENT|COMMON)/[a-z-]+')


class UniqueLoader(yaml.SafeLoader):
    pass


def unique_mapping(loader, node, deep=False):
    out = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in out:
            raise ValueError('duplicate YAML key: ' + str(key))
        out[key] = loader.construct_object(value_node, deep=deep)
    return out


UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping)


def rows(path):
    return [[c.strip().strip('`') for c in line.strip().strip('|').split('|')]
            for line in path.read_text(encoding='utf-8').splitlines() if line.startswith('|')]


def front(path):
    text = path.read_text(encoding='utf-8')
    match = re.match(r'^---\r?\n(.*?)\r?\n---(?:\r?\n|$)', text, re.S)
    return (yaml.load(match[1], Loader=UniqueLoader), text[match.end():]) if match else (None, text)


def audit(include_local=False):
    errors, checks, records = [], [], {}
    source_ids = set()
    source_hashes, local_results = [], []

    def check(ok, path, message):
        checks.append(bool(ok))
        if not ok:
            errors.append({'path': str(path).replace('\\', '/'), 'message': message})

    registry, sources = {}, {}
    for row in rows(ROOT / '证据索引/编号登记表.md'):
        if not ID_RE.fullmatch(row[0] or ''):
            continue
        check(row[0] not in registry, '证据索引/编号登记表.md', '重复登记 ' + row[0])
        registry[row[0]] = row

    allowed_sources = set('design_spec prototype database_metadata source_code api_spec test_record '
                          'environment_observation business_document official_document manual_note'.split())
    local_paths = {}
    if include_local and (ROOT / '.local/source-paths.md').exists():
        for row in rows(ROOT / '.local/source-paths.md'):
            local_paths[row[0]] = row[1]

    for row in rows(ROOT / '证据索引/来源清单.md'):
        if not SOURCE_ID_RE.fullmatch(row[0] or '') or row[1] != '来源':
            continue
        check(row[0] not in sources, '证据索引/来源清单.md', '重复来源 ' + row[0])
        sources[row[0]] = row
        source_ids.add(row[0])
        check(row[4] in allowed_sources, '证据索引/来源清单.md', row[0] + ' 无效来源类型 ' + row[4])
        check(row[0] in registry, '证据索引/来源清单.md', row[0] + ' 来源未登记编号')
        if include_local and row[5].startswith('local-only:'):
            path = Path(local_paths.get(row[0], ''))
            exists = path.is_file()
            actual = hashlib.sha256(path.read_bytes()).hexdigest() if exists else None
            ok = exists and row[8] not in ('', '未计算') and actual and actual.upper() == row[8].upper()
            check(ok, '证据索引/来源清单.md', row[0] + ' 本机来源不存在或哈希不一致')
            local_results.append({'id': row[0], 'exists': exists, 'passed': bool(ok),
                                  'actual_sha256': actual, 'expected_sha256': row[8]})
        if row[5].startswith('local-only:'):
            continue
        if not re.match(r'https?://', row[5]):
            path = (ROOT / '证据索引' / row[5]).resolve()
            check(path.is_file(), '证据索引/来源清单.md', row[0] + ' 原件不存在')
            if path.is_file():
                actual = hashlib.sha256(path.read_bytes()).hexdigest()
                ok = row[8] not in ('', '未计算') and actual.upper() == row[8].upper()
                check(ok, '证据索引/来源清单.md', row[0] + ' 原件哈希不一致')
                source_hashes.append({'id': row[0], 'path': path.relative_to(ROOT).as_posix(),
                                      'passed': ok, 'sha256': actual})

    domains = {row[0]: row[1] for row in rows(ROOT / '证据索引/领域登记表.md')
               if DOMAIN_RE.fullmatch(row[0] or '')}
    channels = {row[0] for row in rows(ROOT / '证据索引/系统与渠道登记表.md')
                if row[0] in ('API', 'WEB', 'CLI', 'MOBILE', 'PC', 'PDA')}

    enums = {
        'lifecycle': ['DRAFT', 'CURRENT', 'ARCHIVED'],
        'maturity': ['VERIFIED', 'PROTOTYPE_ONLY', 'METADATA_ONLY', 'INFERRED', 'NEEDS_VERIFICATION', 'SUPERSEDED'],
        'priority': ['P0', 'P1', 'P2', 'P3', 'unset'],
        'requirement_status': ['proposed', 'accepted', 'rejected', 'deferred', 'implemented'],
        'test_level': ['UI', 'API', 'DATA', 'INTEGRATION', 'REGRESSION'],
        'test_status': ['planned', 'ready', 'blocked', 'obsolete'],
        'result': ['passed', 'failed', 'blocked', 'partial'],
        'data_profile': ['synthetic', 'anonymized', 'readonly_observation'],
        'issue_status': ['open', 'investigating', 'needs_verification', 'resolved', 'closed'],
        'object_type': 'BUSINESS_PROCESS BUSINESS_RULE SCREEN API DB_TABLE DB_COLUMN CODE_MODULE CONFIG_ITEM DOCUMENT ENVIRONMENT TERM'.split(),
        'relation_type': 'IMPLEMENTS VALIDATES READS WRITES CALLS DEPENDS_ON MAPS_TO SUPERSEDES RELATED_TO'.split(),
    }
    spec = {
        'object': ['object_type'], 'claim': ['maturity'],
        'relationship': ['from_id', 'relation_type', 'to_id', 'maturity'],
        'requirement': ['priority', 'requirement_status'],
        'test_case': ['requirement_ids', 'test_level', 'test_status'],
        'test_run': ['test_case_id', 'environment', 'system_version', 'executed_at', 'result', 'data_profile'],
        'issue': ['issue_status'],
    }
    prefix = {'object': 'OBJ', 'claim': 'CLM', 'relationship': 'REL', 'requirement': 'REQ',
              'test_case': 'TC', 'test_run': 'RUN', 'issue': 'ISSUE'}

    standalone_roots = set()
    for marker in ROOT.rglob('.kb-root.json'):
        if marker.parent == ROOT or any(x in marker.relative_to(ROOT).parts
                                        for x in ['.git', '.local', '原始资料', 'node_modules']):
            continue
        try:
            if json.loads(marker.read_text(encoding='utf-8')).get('standalone') is True:
                standalone_roots.add(marker.parent.resolve())
        except Exception as exc:
            check(False, marker.relative_to(ROOT).as_posix(), '独立知识库标记无法解析 ' + str(exc))

    files = [p for p in ROOT.rglob('*.md')
             if not any(x in p.relative_to(ROOT).parts for x in ['.git', '.local', '原始资料', '模板', 'node_modules'])
             and not any(parent in standalone_roots for parent in p.resolve().parents)]
    for path in files:
        rel = path.relative_to(ROOT).as_posix()
        try:
            data, body = front(path)
        except Exception as exc:
            check(False, rel, 'YAML解析失败 ' + str(exc))
            continue
        if not data or not (data.get('id') or data.get('record_type')):
            continue
        typ, record_id = data.get('record_type'), data.get('id')
        check(typ in spec, rel, '未知记录类型 ' + str(typ))
        for key in ['schema_version', 'record_type', 'id', 'system', 'channel', 'domain',
                    'title', 'lifecycle', 'source_ids', 'updated'] + spec.get(typ, []):
            check(key in data, rel, '缺少 ' + key)
            if key not in ['channel', 'domain', 'source_ids', 'requirement_ids']:
                check(data.get(key) is not None and str(data.get(key)) != '', rel, '空值 ' + key)
        check(data.get('schema_version') == 1, rel, 'schema_version必须为整数1')
        check(data.get('system') in SYSTEMS, rel, '未登记系统 ' + str(data.get('system')))
        check(data.get('channel') is None or data.get('channel') in channels, rel,
              '未登记渠道 ' + str(data.get('channel')))
        check(data.get('domain') is None or
              (data.get('domain') in domains and domains[data['domain']] == data.get('system')),
              rel, '无效领域键/系统不符 ' + str(data.get('domain')))
        expected = prefix.get(typ, 'INVALID') + '-' + str(data.get('system')) + r'-\d{4}'
        check(isinstance(record_id, str) and re.fullmatch(expected, record_id) is not None,
              rel, '编号与记录/系统不匹配')
        check(record_id not in records, rel, '重复记录编号 ' + str(record_id))
        records[record_id] = {'data': data, 'path': rel}
        check(record_id in registry, rel, '未登记编号 ' + str(record_id))
        heading = re.search(r'^# (.+)$', body, re.M)
        check(heading is not None and heading[1].strip() == data.get('title'),
              rel, '一级标题与title不一致')
        try:
            value = data.get('updated')
            ok = isinstance(value, str) and date.fromisoformat(value).isoformat() == value
        except (ValueError, TypeError):
            ok = False
        check(ok, rel, 'updated须为带引号YYYY-MM-DD')
        for key, values in enums.items():
            if key in data:
                check(data[key] in values, rel, '无效 ' + key + ': ' + str(data[key]))
        for key in ['source_ids', 'requirement_ids']:
            if key not in data:
                continue
            value = data[key]
            check(isinstance(value, list) and len(value) == len(set(value)),
                  rel, key + '须为无重复数组')
            if isinstance(value, list):
                valid = source_ids if key == 'source_ids' else registry
                for item in value:
                    check(item in valid, rel, key + '未登记 ' + str(item))

    for record_id, item in records.items():
        data, rel = item['data'], item['path']
        for ref in data.get('requirement_ids', []):
            check(ref in records and records[ref]['data']['record_type'] == 'requirement',
                  rel, '需求引用无实际REQ ' + ref)
        for key in ['from_id', 'to_id', 'test_case_id']:
            if key in data:
                check(data[key] in records, rel, key + '无实际记录 ' + str(data[key]))
                if key == 'test_case_id' and data[key] in records:
                    check(records[data[key]]['data']['record_type'] == 'test_case', rel, 'RUN必须引用TC')

    for record_id, row in registry.items():
        if re.match(r'OBJ|CLM|REL|REQ|TC|RUN|ISSUE', record_id) and row[1] != '作废编号':
            check(record_id in records, '证据索引/编号登记表.md', '已登记编号无实际记录 ' + record_id)

    return {
        'audit_at': datetime.now(timezone(timedelta(hours=8))).isoformat(),
        'scope': 'YAML语法/重复键/受控值/登记表/引用与库内来源哈希，不证明需求批准或功能实现',
        'passed': not errors, 'checks': len(checks), 'markdown_files': len(files),
        'records': len(records), 'errors': errors, 'source_hashes': source_hashes,
        'local_sources_checked': include_local, 'local_source_results': local_results,
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out')
    parser.add_argument('--local-sources', action='store_true')
    args = parser.parse_args()
    result = audit(args.local_sources)
    if args.out:
        target = ROOT / args.out
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in result.items() if k != 'source_hashes'}, ensure_ascii=False, indent=2))
    sys.exit(not result['passed'])
