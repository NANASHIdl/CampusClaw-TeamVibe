<script setup lang="ts">
import { getActivePinia } from 'pinia'
import { computed, onScopeDispose, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { createQuiz, readQuiz, submitQuiz, type QuizAttempt, type QuizCounts } from '@/api/quiz'
import { copy } from '@/constants/copy'
import { useDemoStore } from '@/stores/demo'

const props = defineProps<{ materialId: string }>()
const route = useRoute()
const router = useRouter()
const demo = getActivePinia() ? useDemoStore() : null
const quiz = ref<QuizAttempt | null>(null)
const counts = ref<QuizCounts>({ choice: 2, blank: 2, short: 2 })
const kinds = ['choice', 'blank', 'short'] as const
const answers = ref<string[]>([])
const answeredCount = computed(() => answers.value.filter((answer) => answer.trim()).length)
const busy = ref(false)
const error = ref('')
const configured = computed(() => Object.values(counts.value).some(Boolean))
const complete = computed(
  () => answers.value.length > 0 && answers.value.every((answer) => answer.trim()),
)
let operation = 0

const reviewFilter = ref<'all' | 'incorrect' | 'short'>('all')
const reviewMarks = computed(() =>
  (quiz.value?.result?.marks ?? [])
    .map((mark, index) => ({ mark, index }))
    .filter(
      ({ mark }) =>
        reviewFilter.value === 'all' ||
        (reviewFilter.value === 'incorrect' ? mark.correct === false : mark.correct === null),
    ),
)
watch(
  () => quiz.value?.id,
  () => {
    reviewFilter.value = 'all'
  },
)

function setAttempt(attempt: QuizAttempt): void {
  quiz.value = attempt
  answers.value =
    attempt.result?.marks.map((mark) => mark.answer) ?? attempt.questions.map(() => '')
}

async function run(action: () => Promise<QuizAttempt>, remember = false): Promise<void> {
  const current = ++operation
  busy.value = true
  error.value = ''
  try {
    const attempt = await action()
    if (current !== operation) return
    if (attempt.material_id !== props.materialId) throw new Error(copy.error.notFound)
    setAttempt(attempt)
    if (demo?.demoQuizId === attempt.id && demo.demoMaterialId === props.materialId) {
      demo.completeAction(
        'student-quiz',
        Boolean(attempt.result?.marks.length),
        attempt.result?.marks.length
          ? copy.demoTour.steps.studentQuiz.done
          : copy.demoTour.steps.studentQuiz.noResult,
      )
    }
    if (remember) await router.replace({ query: { ...route.query, quiz: attempt.id } })
  } catch (cause) {
    if (current === operation) {
      error.value = (cause as Error).message || copy.error.unknown
      if (demo?.demoQuizId && demo.demoQuizId === route.query.quiz) {
        demo.completeAction('student-quiz', false, error.value)
      }
    }
  } finally {
    if (current === operation) busy.value = false
  }
}

function generate(): void {
  if (!busy.value && configured.value)
    void run(() => createQuiz(props.materialId, counts.value), true)
}

function submit(): void {
  const attempt = quiz.value
  if (attempt && !attempt.result && complete.value && !busy.value) {
    void run(() => submitQuiz(attempt.id, answers.value))
  }
}

function restore(): void {
  const id = route.query.quiz
  if (id === quiz.value?.id || (id == null && !quiz.value)) return
  operation++
  busy.value = false
  error.value = ''
  quiz.value = null
  answers.value = []
  if (typeof id === 'string') void run(() => readQuiz(id))
}

function reset(): void {
  const query = { ...route.query }
  delete query.quiz
  void router.replace({ query })
}

watch(() => route.query.quiz, restore, { immediate: true })
onScopeDispose(() => operation++)
</script>

<template>
  <section class="cc-card cc-card--padded">
    <h2 class="cc-section__title">{{ copy.quiz.title }}</h2>
    <el-skeleton v-if="busy && !quiz" :rows="3" animated />
    <el-empty v-if="error" :description="error">
      <el-button v-if="!quiz && route.query.quiz" @click="restore">
        <span>{{ copy.viewState.errorRetry }}</span>
      </el-button>
    </el-empty>
    <form v-if="!quiz && !busy" @submit.prevent="generate">
      <p>{{ copy.quiz.configure }}</p>
      <p v-for="kind in kinds" :key="kind">
        <label>
          {{ copy.quiz.kinds[kind] }}
          <select v-model="counts[kind]">
            <option v-for="count in 5" :key="count" :value="count - 1">{{ count - 1 }}</option>
          </select>
        </label>
      </p>
      <el-button native-type="submit" type="primary" :disabled="!configured">
        <span>{{ copy.quiz.generate }}</span>
      </el-button>
    </form>
    <form v-if="quiz && !quiz.result" @submit.prevent="submit">
      <p role="status" aria-live="polite" aria-atomic="true">
        {{
          copy.quiz.progress
            .replace('{answered}', String(answeredCount))
            .replace('{total}', String(quiz.questions.length))
        }}
        {{
          complete
            ? copy.quiz.readyToSubmit
            : copy.quiz.remaining.replace('{count}', String(quiz.questions.length - answeredCount))
        }}
      </p>
      <ol>
        <li v-for="(question, index) in quiz.questions" :key="index">
          <fieldset :disabled="busy">
            <legend>{{ copy.quiz.kinds[question.kind] }} · {{ question.prompt }}</legend>
            <div v-for="option in question.options" :key="option">
              <label>
                <input
                  v-model="answers[index]"
                  type="radio"
                  :name="`question-${index}`"
                  :value="option"
                />
                <span>{{ option }}</span>
              </label>
            </div>
            <el-input
              v-if="question.kind !== 'choice'"
              v-model="answers[index]"
              :aria-label="question.prompt"
              :type="question.kind === 'short' ? 'textarea' : 'text'"
              :maxlength="1000"
              :disabled="busy"
            />
          </fieldset>
        </li>
      </ol>
      <el-button native-type="submit" type="primary" :loading="busy" :disabled="!complete">
        <span>{{ copy.quiz.submit }}</span>
      </el-button>
      <el-button :disabled="busy" @click="reset">{{ copy.quiz.restart }}</el-button>
    </form>
    <div v-if="quiz?.result">
      <p v-if="quiz.result.objective_total">
        {{ copy.quiz.score }} {{ quiz.result.score }} / {{ quiz.result.objective_total }}
      </p>
      <p v-else>{{ copy.quiz.selfCheck }}</p>
      <p>
        <label>
          <span>{{ copy.quiz.reviewFilter }}</span>
          <select v-model="reviewFilter">
            <option value="all">{{ copy.quiz.reviewAll }}</option>
            <option value="incorrect">{{ copy.quiz.reviewIncorrect }}</option>
            <option value="short">{{ copy.quiz.reviewShort }}</option>
          </select>
        </label>
      </p>
      <el-empty
        v-if="reviewMarks.length === 0"
        :description="reviewFilter === 'incorrect' ? copy.quiz.noIncorrect : copy.quiz.noShort"
      />
      <ol>
        <li v-for="{ mark, index } in reviewMarks" :key="index" :value="index + 1">
          <p>
            <strong>{{ quiz.questions[index]?.prompt }}</strong>
          </p>
          <el-tag :type="mark.correct === null ? 'info' : mark.correct ? 'success' : 'danger'">
            {{
              mark.correct === null
                ? copy.quiz.selfCheck
                : mark.correct
                  ? copy.quiz.correct
                  : copy.quiz.incorrect
            }}
          </el-tag>
          <p>{{ copy.quiz.yours }} {{ mark.answer }}</p>
          <p>{{ copy.quiz.reference }} {{ mark.reference }}</p>
          <p class="cc-hint">
            {{ copy.quiz.source }} #{{ mark.source.chunk_index }} · {{ mark.source.excerpt }}
          </p>
        </li>
      </ol>
      <el-button @click="reset">{{ copy.quiz.restart }}</el-button>
    </div>
  </section>
</template>
