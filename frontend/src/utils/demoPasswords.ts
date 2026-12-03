export type DemoRole = 'teacher' | 'student'

export function readDemoPasswords(source: string): Partial<Record<DemoRole, string>> {
  const passwords: Partial<Record<DemoRole, string>> = {}
  for (const line of source.split(/\r?\n/)) {
    const entry = /^\s*(?:export\s+)?SEED_(TEACHER|STUDENT)_PASSWORD\s*=\s*(.*)$/.exec(line)
    if (!entry) continue
    const role = entry[1] === 'TEACHER' ? 'teacher' : 'student'
    const value = entry[2].trim()
    const quoted = /^(["'])(.*?)\1(?:\s*#.*|\s*)$/.exec(value)
    let password = value.replace(/(?:^|\s+)#.*$/, '').trimEnd()
    if (quoted) {
      password = quoted[2]
    } else if (/^["']/.test(value)) {
      delete passwords[role]
      continue
    }
    if (password.length >= 8 && password.length <= 72) passwords[role] = password
    else delete passwords[role]
  }
  return passwords
}
