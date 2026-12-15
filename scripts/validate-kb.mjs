import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const excludedDirectories = new Set(['.git', '.local', '原始资料', 'node_modules']);
const markdownFiles = [];
const errors = [];
const standaloneKnowledgeBases = [];

// 本库受控值：业务记录系统代码 AGENT/COMMON；来源与资料包项目前缀 CY。
const SYSTEM_CODES = ['AGENT', 'COMMON'];
const SOURCE_ID_RE = /^SRC-CY-\d{4}$/;
const RECORD_ID_RE = new RegExp(`^(OBJ|CLM|REL|REQ|TC|RUN|ISSUE)-(${SYSTEM_CODES.join('|')})-(\\d{4})$`);
const REQUIREMENT_ID_RE = new RegExp(`^REQ-(${SYSTEM_CODES.join('|')})-\\d{4}$`);

function collectMarkdown(directory) {
  for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
    if (entry.isDirectory() && excludedDirectories.has(entry.name)) continue;
    const absolutePath = path.join(directory, entry.name);
    if (entry.isDirectory() && fs.existsSync(path.join(absolutePath, '.kb-root.json'))) {
      try {
        const config = JSON.parse(fs.readFileSync(path.join(absolutePath, '.kb-root.json'), 'utf8'));
        if (config.standalone === true) {
          standaloneKnowledgeBases.push(path.relative(root, absolutePath));
          continue;
        }
      } catch {
        errors.push(`${path.relative(root, absolutePath)}: 独立知识库标记无法解析`);
      }
    }
    if (entry.isDirectory()) collectMarkdown(absolutePath);
    else if (entry.isFile() && entry.name.toLowerCase().endsWith('.md')) markdownFiles.push(absolutePath);
  }
}

function relative(file) {
  return path.relative(root, file).split(path.sep).join('/');
}

function fail(file, message) {
  errors.push(`${relative(file)}: ${message}`);
}

function stripCodeBlocks(markdown) {
  return markdown.replace(/^\s*```[^\n]*\n[\s\S]*?^\s*```\s*$/gm, '');
}

function checkLinks(file, markdown) {
  const content = stripCodeBlocks(markdown);
  const links = /\[[^\]]*\]\((<[^>]+>|[^)\s]+)(?:\s+[^)]*)?\)/g;
  for (const match of content.matchAll(links)) {
    let target = match[1].replace(/^<|>$/g, '');
    if (/^(?:https?:|mailto:|data:|#)/i.test(target)) continue;
    target = target.split(/[?#]/, 1)[0];
    if (!target) continue;

    try {
      target = decodeURIComponent(target);
    } catch {
      fail(file, `链接包含无效 URL 编码: ${match[1]}`);
      continue;
    }

    const destination = target.startsWith('/')
      ? path.resolve(root, `.${target}`)
      : path.resolve(path.dirname(file), target);
    if (!destination.startsWith(`${root}${path.sep}`) && destination !== root) {
      fail(file, `链接越出知识库目录: ${match[1]}`);
    } else if (!fs.existsSync(destination)) {
      fail(file, `链接目标不存在: ${match[1]}`);
    }
  }
}

function parseFrontMatter(markdown) {
  const match = markdown.match(/^---\r?\n([\s\S]*?)\r?\n---(?:\r?\n|$)/);
  if (!match) return null;

  const lines = match[1].split(/\r?\n/);
  const fields = new Map();
  for (let index = 0; index < lines.length; index += 1) {
    const field = lines[index].match(/^([A-Za-z_][A-Za-z0-9_]*):(?:\s*(.*))?$/);
    if (!field) continue;
    fields.set(field[1], { value: (field[2] ?? '').replace(/\s+#.*$/, '').trim(), index });
  }
  return { fields, lines };
}

function scalar(fields, name) {
  const value = fields.get(name)?.value ?? '';
  return value.replace(/^(['"])(.*)\1$/, '$2');
}

function listField(frontMatter, file, name) {
  const field = frontMatter.fields.get(name);
  if (!field) return [];
  if (field.value.startsWith('[') && field.value.endsWith(']')) {
    const inner = field.value.slice(1, -1).trim();
    return inner ? inner.split(',').map((item) => item.trim().replace(/^(['"])(.*)\1$/, '$2')) : [];
  }
  if (field.value) {
    fail(file, `${name} 必须使用 YAML 数组`);
    return [];
  }

  const values = [];
  for (let index = field.index + 1; index < frontMatter.lines.length; index += 1) {
    const line = frontMatter.lines[index];
    if (!line.trim()) continue;
    if (!/^\s+-\s+/.test(line)) break;
    values.push(line.replace(/^\s+-\s+/, '').trim().replace(/^(['"])(.*)\1$/, '$2'));
  }
  return values;
}

function tableIds(file, columnIndex, typeIndex = null, requiredType = null) {
  const ids = new Set();
  for (const line of fs.readFileSync(file, 'utf8').split(/\r?\n/)) {
    if (!line.startsWith('|')) continue;
    const cells = line.split('|').map((cell) => cell.trim().replace(/^`|`$/g, ''));
    const id = cells[columnIndex];
    if (/^(?:PKG|SRC|OBJ|CLM|REL|REQ|TC|RUN|ISSUE)-(?:CY|AGENT|COMMON)-\d{4}$/.test(id ?? '') &&
      (requiredType === null || cells[typeIndex] === requiredType)) {
      ids.add(id);
    }
  }
  return ids;
}

function validateRecord(file, markdown, registeredIds, registeredSources, seenIds) {
  if (relative(file).startsWith('模板/')) return;
  const frontMatter = parseFrontMatter(markdown);
  if (!frontMatter) return;

  const { fields } = frontMatter;
  const id = scalar(fields, 'id');
  const recordType = scalar(fields, 'record_type');
  if (!id && !recordType) return;
  if (!id || !recordType) {
    fail(file, '编号记录必须同时填写 id 和 record_type');
    return;
  }

  const required = [
    'schema_version', 'record_type', 'id', 'system', 'channel', 'domain',
    'title', 'lifecycle', 'source_ids', 'updated',
  ];
  const specific = {
    object: ['object_type'],
    claim: ['maturity'],
    relationship: ['from_id', 'relation_type', 'to_id', 'maturity'],
    requirement: ['priority', 'requirement_status'],
    test_case: ['requirement_ids', 'test_level', 'test_status'],
    test_run: ['test_case_id', 'environment', 'system_version', 'executed_at', 'result', 'data_profile'],
    issue: ['issue_status'],
  };
  if (!specific[recordType]) fail(file, `未知 record_type: ${recordType}`);
  for (const name of [...required, ...(specific[recordType] ?? [])]) {
    if (!fields.has(name)) fail(file, `缺少必填元数据字段: ${name}`);
  }

  for (const name of [...required, ...(specific[recordType] ?? [])]) {
    if (['source_ids', 'requirement_ids'].includes(name)) continue;
    const value = scalar(fields, name);
    if (!value) fail(file, `元数据字段不能为空: ${name}`);
  }

  if (scalar(fields, 'schema_version') !== '1') fail(file, 'schema_version 必须为 1');
  const prefixByType = {
    object: 'OBJ', claim: 'CLM', relationship: 'REL', requirement: 'REQ',
    test_case: 'TC', test_run: 'RUN', issue: 'ISSUE',
  };
  const idMatch = id.match(RECORD_ID_RE);
  if (!idMatch || idMatch[1] !== prefixByType[recordType]) {
    fail(file, `id ${id} 与 record_type ${recordType} 不匹配`);
  } else if (scalar(fields, 'system') !== idMatch[2]) {
    fail(file, `system 应与编号中的系统代码一致: ${id}`);
  }
  if (seenIds.has(id)) fail(file, `编号重复: ${id}`);
  seenIds.add(id);
  if (!registeredIds.has(id)) fail(file, `编号未登记在证据索引/编号登记表.md: ${id}`);

  const lifecycle = scalar(fields, 'lifecycle');
  if (!['DRAFT', 'CURRENT', 'ARCHIVED'].includes(lifecycle)) fail(file, `无效 lifecycle: ${lifecycle}`);
  const updated = scalar(fields, 'updated');
  const parsedDate = /^\d{4}-\d{2}-\d{2}$/.test(updated) ? new Date(`${updated}T00:00:00Z`) : null;
  if (!parsedDate || Number.isNaN(parsedDate.getTime()) || parsedDate.toISOString().slice(0, 10) !== updated) {
    fail(file, `updated 必须是 YYYY-MM-DD 日期: ${updated}`);
  }
  if (fields.has('maturity') && ![
    'VERIFIED', 'PROTOTYPE_ONLY', 'METADATA_ONLY', 'INFERRED', 'NEEDS_VERIFICATION', 'SUPERSEDED',
  ].includes(scalar(fields, 'maturity'))) fail(file, `无效 maturity: ${scalar(fields, 'maturity')}`);

  for (const sourceId of listField(frontMatter, file, 'source_ids')) {
    if (!SOURCE_ID_RE.test(sourceId)) fail(file, `source_ids 只能引用具体 SRC-CY 编号: ${sourceId}`);
    else if (!registeredSources.has(sourceId)) fail(file, `来源编号未登记或不是来源类型: ${sourceId}`);
  }
  for (const requirementId of listField(frontMatter, file, 'requirement_ids')) {
    if (!REQUIREMENT_ID_RE.test(requirementId) || !registeredIds.has(requirementId)) {
      fail(file, `requirement_ids 必须引用已登记的 REQ 编号: ${requirementId}`);
    }
  }
  for (const name of ['from_id', 'to_id', 'test_case_id']) {
    if (!fields.has(name)) continue;
    const reference = scalar(fields, name);
    if (!registeredIds.has(reference)) fail(file, `${name} 未在编号登记表中登记: ${reference}`);
  }
}

collectMarkdown(root);
if (standaloneKnowledgeBases.length) {
  console.log(`独立知识库另行校验：${standaloneKnowledgeBases.join('、')}`);
}
const registryPath = path.join(root, '证据索引', '编号登记表.md');
const sourceListPath = path.join(root, '证据索引', '来源清单.md');
const registeredIds = tableIds(registryPath, 1);
const registeredSources = tableIds(sourceListPath, 1, 2, '来源');
const seenIds = new Set();

for (const file of markdownFiles) {
  const markdown = fs.readFileSync(file, 'utf8');
  if (/\b[A-Z]:\\(?:Users|Documents and Settings)\\|\/Users\//i.test(markdown)) {
    fail(file, '发现疑似个人绝对路径；请改用 local-only:<编号> 并把真实路径放在 .local/');
  }
  checkLinks(file, markdown);
  validateRecord(file, markdown, registeredIds, registeredSources, seenIds);
}

if (errors.length) {
  console.error(`知识库检查失败，共 ${errors.length} 项：`);
  for (const error of errors) console.error(`- ${error}`);
  process.exitCode = 1;
} else {
  console.log(`知识库检查通过：${markdownFiles.length} 个 Markdown 文件，链接、元数据及来源引用有效。`);
}
