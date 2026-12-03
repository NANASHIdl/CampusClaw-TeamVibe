<script setup lang="ts">
/**
 * 手动演示控制条，跨页面保留当前步骤与讲解。
 */

import { computed } from 'vue'

import { copy } from '@/constants/copy'
import { useDemoStore } from '@/stores/demo'

const demo = useDemoStore()

const roleLabel = computed(() => {
  if (demo.currentStep.role === 'teacher') return copy.demoTour.roleTeacher
  if (demo.currentStep.role === 'student') return copy.demoTour.roleStudent
  return copy.demoTour.roleSystem
})

const roleTagType = computed(() => {
  if (demo.currentStep.role === 'teacher') return 'warning'
  if (demo.currentStep.role === 'student') return 'success'
  return 'info'
})

const counterText = computed(() =>
  copy.demoTour.stepCounter
    .replace('{current}', String(demo.currentIndex + 1))
    .replace('{total}', String(demo.totalSteps)),
)
</script>

<template>
  <aside v-if="demo.active" class="cc-demo-bar" aria-live="polite">
    <div class="cc-demo-bar__inner">
      <div class="cc-demo-bar__info">
        <el-tag size="small">{{ copy.demoTour.sampleTag }}</el-tag>
        <el-tag :type="roleTagType" size="small" effect="dark">{{ roleLabel }}</el-tag>
        <el-tag v-if="demo.finished" type="success" size="small">
          {{ copy.demoTour.finishedTag }}
        </el-tag>
        <el-tag v-else-if="!demo.running" type="danger" size="small">
          {{ copy.demoTour.failedTag }}
        </el-tag>
        <span class="cc-demo-bar__step">{{ counterText }} · {{ demo.currentStep.title }}</span>
        <span class="cc-demo-bar__status">{{ demo.statusText }}</span>
        <span v-if="demo.warningText" class="cc-demo-bar__warn">{{ demo.warningText }}</span>
      </div>

      <div class="cc-demo-bar__actions">
        <el-button
          v-if="demo.running"
          type="primary"
          size="small"
          :disabled="!demo.canAdvance"
          @click="demo.nextStep()"
        >
          {{ copy.demoTour.next }}
        </el-button>
        <el-button size="small" type="danger" plain @click="demo.exit()">
          {{ demo.running ? copy.demoTour.stop : copy.demoTour.close }}
        </el-button>
      </div>
      <p class="cc-demo-bar__caption">{{ demo.currentStep.description }}</p>
    </div>
  </aside>
</template>
