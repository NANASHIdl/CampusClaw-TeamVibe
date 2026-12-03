import { expect, it } from 'vitest'

import { readDemoPasswords } from '../demoPasswords'

it('DAF-01 从本机配置读取两种角色的口令，只返回填表所需的字段', () => {
  expect(
    readDemoPasswords(
      [
        'SEED_TEACHER_PASSWORD="teacher # sample" # comment',
        "export SEED_STUDENT_PASSWORD='student sample'",
        'LLM_API_KEY="unrelated-value"',
      ].join('\r\n'),
    ),
  ).toEqual({ teacher: 'teacher # sample', student: 'student sample' })
})

it('DAF-02 / DAF-04 忽略缺失、空值和格式错误的口令', () => {
  expect(
    readDemoPasswords(
      'SEED_TEACHER_PASSWORD="previous-value"\nSEED_TEACHER_PASSWORD= # cleared\nSEED_STUDENT_PASSWORD="unterminated',
    ),
  ).toEqual({})
})
