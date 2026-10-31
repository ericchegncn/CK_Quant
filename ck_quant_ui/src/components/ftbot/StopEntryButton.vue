<script setup lang="ts">
import { useI18n } from 'vue-i18n';
import type { Trade } from '@/types';
import { BotStates } from '@/types';

const props = defineProps<{
  /** 当前列表里展示的持仓（决定了按钮作用在哪些 bot 上） */
  trades: Trade[];
}>();

const { t } = useI18n();
const botStore = useBotStore();
const { confirm } = useConfirmBox();

const busy = ref(false);

/**
 * 与 CloseAllTradesButton 同一套目标解析：只作用于「当前列表里出现的 bot」，
 * 多 bot 合并视图下不会漏掉/错伤其它 bot。
 */
const targetBotIds = computed(() => {
  const ids = props.trades
    .map((trade) => (trade as Trade & { botId?: string }).botId)
    .filter((value): value is string => typeof value === 'string' && value.length > 0);
  const unique = [...new Set(ids)];
  return unique.length > 0 ? unique : [botStore.selectedBot].filter((v) => v.length > 0);
});

const targetBots = computed(() =>
  targetBotIds.value
    .map((botId) => botStore.allBotStores.find((bot) => bot.botId === botId))
    .filter((bot): bot is NonNullable<typeof bot> => Boolean(bot)),
);

const runningBots = computed(() =>
  targetBots.value.filter((bot) => bot.botState?.state === BotStates.RUNNING),
);
const pausedBots = computed(() =>
  targetBots.value.filter((bot) => bot.botState?.state === BotStates.PAUSED),
);

/** pause / resume 只对「真在交易」的 bot 有意义（webserver / 回测模式没有入场可停） */
const allTrading = computed(
  () => targetBots.value.length > 0 && targetBots.value.every((bot) => bot.isTrading),
);

/**
 * - 有 bot 在跑 → 停止开仓（POST /pause）
 * - 全部已暂停 → 恢复开仓（POST /start，本仓没有 /resume）
 * - 其它（stopped / 离线 / 无状态）→ 禁用
 */
const mode = computed<'pause' | 'resume' | 'unavailable'>(() => {
  if (runningBots.value.length > 0) return 'pause';
  if (targetBots.value.length > 0 && pausedBots.value.length === targetBots.value.length) {
    return 'resume';
  }
  return 'unavailable';
});

const isStop = computed(() => mode.value === 'pause');
/** 只有「全部已暂停」才显示恢复；不可用时沿用「停止开仓」标签（禁用 + tooltip 说明） */
const isResume = computed(() => mode.value === 'resume');

const disabled = computed(
  () => busy.value || mode.value === 'unavailable' || !allTrading.value,
);

const label = computed(() =>
  isResume.value ? t('workspace.resumeEntry') : t('workspace.stopEntry'),
);
const icon = computed(() =>
  isResume.value ? 'mdi:play-circle-outline' : 'mdi:pause-circle-outline',
);
const tooltip = computed(() => {
  if (mode.value === 'unavailable') return t('workspace.stopEntryUnavailable');
  return isResume.value ? t('workspace.resumeEntryHint') : t('workspace.stopEntryHint');
});

async function toggleEntry() {
  if (disabled.value) return;

  // 停止/恢复开仓会影响后续所有开仓，必须先确认一次。
  const confirmed = await confirm({
    title: isStop.value ? t('workspace.stopEntry') : t('workspace.resumeEntry'),
    message: isStop.value
      ? t('workspace.confirmStopEntry')
      : t('workspace.confirmResumeEntry'),
    confirmText: t('workspace.confirm'),
  });
  if (!confirmed) return;

  const targets = isStop.value ? runningBots.value : pausedBots.value;
  if (targets.length === 0) return;

  busy.value = true;
  try {
    await Promise.all(
      targets.map((bot) => (isStop.value ? bot.pauseBot() : bot.resumeBot())),
    );
    showAlert(
      isStop.value ? t('workspace.stopEntryDone') : t('workspace.resumeEntryDone'),
      'success',
    );
  } catch (error) {
    const err = error as { response?: { data?: { error?: string } }; message?: string };
    const detail = err?.response?.data?.error ?? err?.message ?? '';
    showAlert(t('workspace.entryToggleFailed', { msg: detail }), 'error');
  } finally {
    // 不信本地状态：无论成败都从 /show_config 重拉一次，按钮文案跟着真实状态走。
    await Promise.all(
      targetBots.value.map((bot) => bot.getState().catch(() => undefined)),
    );
    busy.value = false;
  }
}
</script>

<template>
  <UButton
    color="neutral"
    variant="outline"
    size="sm"
    :icon="icon"
    :loading="busy"
    :disabled="disabled"
    :title="tooltip"
    :label="label"
    @click="toggleEntry"
  />
</template>
