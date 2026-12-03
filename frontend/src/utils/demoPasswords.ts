export type DemoRole = 'teacher' | 'student'

const doubleQuoteControls: Partial<Record<string, string>> = {
  a: '\x07',
  b: '\b',
  f: '\f',
  n: '\n',
  r: '\r',
  t: '\t',
  v: '\v',
}

export function readDemoPasswords(source: string): Partial<Record<DemoRole, string>> {
  const passwords: Partial<Record<DemoRole, string>> = {}
  for (const line of source.split(/\r?\n/)) {
    const entry = /^\s*(?:export\s+)?SEED_(TEACHER|STUDENT)_PASSWORD\s*=\s*(.*)$/.exec(line)
    if (!entry) continue
    const role = entry[1] === 'TEACHER' ? 'teacher' : 'student'
    const value = entry[2].trim()
    const singleQuoted = /^'((?:\\.|[^'\\])*)'\s*(?:#.*)?$/.exec(value)
    const doubleQuoted = /^"((?:\\.|[^"\\])*)"\s*(?:#.*)?$/.exec(value)
    let password = value.replace(/(?:^|\s+)#.*$/, '').trimEnd()
    if (singleQuoted) {
      password = singleQuoted[1].replace(/\\([\\'])/g, '$1')
    } else if (doubleQuoted) {
      password = doubleQuoted[1].replace(/\\([\\'"abfnrtv])/g, (_, character: string) => {
        return doubleQuoteControls[character] ?? character
      })
    } else if (/^["']/.test(value)) {
      delete passwords[role]
      continue
    }
    if (password.length >= 8 && password.length <= 72) passwords[role] = password
    else delete passwords[role]
  }
  return passwords
}
