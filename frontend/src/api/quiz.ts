import { request } from './client'

export type QuestionKind = 'choice' | 'blank' | 'short'
export type QuizCounts = Record<QuestionKind, number>

export interface QuizAttempt {
  id: string
  material_id: string
  questions: { kind: QuestionKind; prompt: string; options: string[] }[]
  result: {
    score: number
    objective_total: number
    marks: {
      answer: string
      reference: string
      correct: boolean | null
      source: { chunk_index: number; excerpt: string }
    }[]
  } | null
}

const url = '/quiz-attempts'

export function createQuiz(materialId: string, counts: QuizCounts): Promise<QuizAttempt> {
  return request({ url, method: 'post', data: { material_id: materialId, ...counts } })
}

export function readQuiz(id: string): Promise<QuizAttempt> {
  return request({ url: `${url}/${encodeURIComponent(id)}`, method: 'get' })
}

export function submitQuiz(id: string, answers: string[]): Promise<QuizAttempt> {
  return request({
    url: `${url}/${encodeURIComponent(id)}/submission`,
    method: 'put',
    data: { answers },
  })
}
