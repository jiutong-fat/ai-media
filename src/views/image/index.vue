<template>
    <div class="page">
        <header class="page__header">
            <button type="button" class="page__back" aria-label="返回" @click="router.back()">
                <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                    <path d="M15 19l-7-7 7-7" stroke="currentColor" stroke-width="1.75" stroke-linecap="round"
                        stroke-linejoin="round" />
                </svg>
            </button>
            <div class="page__titles">
                <h1 class="page__title">图片处理</h1>
                <p class="page__subtitle">上传图片，选择功能后开始处理</p>
            </div>
        </header>

        <div class="page__grid">
            <section class="panel panel--preview">
                <h2 class="panel__heading">预览</h2>
                <div class="dropzone" :class="{ 'dropzone--active': isDragging, 'dropzone--has-image': previewUrl }"
                    @dragover.prevent="isDragging = true" @dragleave.prevent="isDragging = false"
                    @click="triggerFilePick">
                    <template v-if="previewUrl">
                        <img :src="previewUrl" alt="预览" class="preview-img" />
                        <div class="preview-meta">
                            <span class="preview-name">{{ fileName }}</span>
                            <button type="button" class="preview-replace" @click.stop="triggerFilePick">
                                更换图片
                            </button>
                        </div>
                    </template>
                    <template v-else>
                        <span class="dropzone__icon" aria-hidden="true">
                            <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                                <path
                                    d="M12 16V4m0 0 4 4m-4-4L8 8M4 20h16a1 1 0 0 0 1-1v-3.5a1 1 0 0 0-.37-.78l-4.63-3.7a1 1 0 0 0-1.26 0l-2.11 1.69a1 1 0 0 1-1.26 0L5.37 11.72A1 1 0 0 0 5 12.5V19a1 1 0 0 0 1 1Z"
                                    stroke="currentColor" stroke-width="1.5" stroke-linecap="round"
                                    stroke-linejoin="round" />
                            </svg>
                        </span>
                        <p class="dropzone__title">点击或拖拽上传</p>
                        <p class="dropzone__hint">支持 JPG、PNG、WebP、GIF 等常见格式</p>
                    </template>
                </div>
            </section>

            <section class="panel panel--tools">
                <h2 class="panel__heading">功能</h2>
                <p class="panel__lead">选择一项处理方式</p>

                <ul class="feature-list" role="list">
                    <li v-for="item in features" :key="item.id">
                        <label class="feature" :class="{ 'feature--checked': selectedId === item.id }">
                            <input v-model="selectedId" type="radio" class="feature__input" name="feature"
                                :value="item.id" />
                            <span class="feature__icon" v-html="item.icon" />
                            <span class="feature__text">
                                <span class="feature__title">{{ item.label }}</span>
                                <span class="feature__desc">{{ item.desc }}</span>
                            </span>
                            <span class="feature__check" aria-hidden="true">
                                <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                                    <path d="M5 13l4 4L19 7" stroke="currentColor" stroke-width="2"
                                        stroke-linecap="round" stroke-linejoin="round" />
                                </svg>
                            </span>
                        </label>
                    </li>
                </ul>

                <div v-if="selectedId === 'convert'" class="sub-options">
                    <span class="sub-options__label">目标格式</span>
                    <select v-model="targetFormat" class="sub-options__select">
                        <option value="png">PNG</option>
                        <option value="jpeg">JPEG</option>
                        <option value="webp">WebP</option>
                    </select>
                </div>

                <div class="progress-block" :class="{ 'progress-block--visible': showProgress }">
                    <div class="progress-head">
                        <span class="progress-label">{{ progressLabel }}</span>
                        <span class="progress-value">{{ Math.round(progress) }}%</span>
                    </div>
                    <div class="progress-track" role="progressbar" :aria-valuenow="Math.round(progress)"
                        aria-valuemin="0" aria-valuemax="100">
                        <div class="progress-fill" :style="{ width: `${progress}%` }" />
                    </div>
                </div>

                <button type="button" class="btn-primary" :disabled="!previewUrl || isProcessing" @click="startProcess">
                    {{ isProcessing ? "处理中…" : "开始处理" }}
                </button>
            </section>
        </div>
    </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import { useRouter } from "vue-router";
import { open } from '@tauri-apps/plugin-dialog'
import { convertFileSrc } from '@tauri-apps/api/core'
import { invoke } from '@tauri-apps/api/core'
import { listen } from '@tauri-apps/api/event'

const router = useRouter();

type FeatureId = "convert" | "compress" | "watermark" | "denoise" | "upscale";

const features: { id: FeatureId; label: string; desc: string; icon: string }[] = [
    {
        id: "convert",
        label: "格式转化",
        desc: "导出为 PNG / JPEG / WebP",
        icon: `<svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg"><path d="M8 7h12M8 12h12M8 17h12M4 7h.01M4 12h.01M4 17h.01" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>`,
    },
    {
        id: "compress",
        label: "无损压缩",
        desc: "减小体积，尽量保留画质",
        icon: `<svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg"><path d="M4 8V6a2 2 0 0 1 2-2h2M4 16v2a2 2 0 0 0 2 2h2m8-16h2a2 2 0 0 1 2 2v2m0 8v2a2 2 0 0 1-2 2h-2M9 9l6 6m0-6-6 6" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>`,
    },
    {
        id: "watermark",
        label: "去除水印",
        desc: "智能抹除明显水印区域",
        icon: `<svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg"><path d="M4 7a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7Z" stroke="currentColor" stroke-width="1.5"/><path d="M8.5 15.5 15 9l4 4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>`,
    },
    {
        id: "denoise",
        label: "降噪",
        desc: "柔化噪点，画面更干净",
        icon: `<svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg"><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M5.6 18.4 7 17M17 7l1.4-1.4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/><circle cx="12" cy="12" r="4" stroke="currentColor" stroke-width="1.5"/></svg>`,
    },
    {
        id: "upscale",
        label: "高清化",
        desc: "提升清晰度与细节",
        icon: `<svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg"><path d="M12 3v4m0 10v4M3 12h4m10 0h4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/><circle cx="12" cy="12" r="3" stroke="currentColor" stroke-width="1.5"/><path d="M19 5 5 19" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>`,
    },
];

const previewUrl = ref<string | null>(null);
const fileName = ref("");
const selectedId = ref<FeatureId>("convert");
const targetFormat = ref<"png" | "jpeg" | "webp">("png");
const progress = ref(0);
const isProcessing = ref(false);
const isDragging = ref(false);
let objectUrl: string | null = null;

const showProgress = computed(() => isProcessing.value || progress.value > 0);

const progressLabel = computed(() => {
    if (!isProcessing.value && progress.value >= 100) return "已完成";
    if (isProcessing.value) return "正在处理";
    return "等待开始";
});

function revokePreview() {
    if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
        objectUrl = null;
    }
    previewUrl.value = null;
    fileName.value = "";
}
let filePath = "";
function setFile(p: string) {
    revokePreview();
    filePath = p;
    previewUrl.value = convertFileSrc(p);
    fileName.value = p.split(/[/\\]/).pop() || "image.jpg";
    progress.value = 0;
}

async function triggerFilePick() {
    const path = await open({
        filters: [
            {
                name: 'Images',
                extensions: ['jpg', 'jpeg', 'png', 'webp', 'gif']
            }
        ]
    })
    if (path) {
        setFile(path as string);
    }
}

let progressTimer: ReturnType<typeof setInterval> | null = null;

function startProcess() {
    if (!previewUrl.value || isProcessing.value) return;
    isProcessing.value = true;
    progress.value = 0;
    invoke("image_process", { path: filePath, feature: selectedId.value }).then((result) => {
        console.log(result);
    });
}
onMounted(() => {
    listen("progress", (event) => {
        const { func, progress: payloadProgress } = event.payload as {
            func: string;
            progress: number;
        };
        if (func === "watermark") {
            progress.value = payloadProgress;
        }
    });
});
onUnmounted(() => {
    if (progressTimer) clearInterval(progressTimer);
    revokePreview();
});
</script>

<style scoped>
.page {
    min-height: 100%;
    padding: clamp(1rem, 3vw, 1.75rem) clamp(1.25rem, 4vw, 2.5rem) 2rem;
    background:
        radial-gradient(100% 70% at 0% 0%, rgba(99, 102, 241, 0.1) 0%, transparent 55%),
        radial-gradient(80% 50% at 100% 20%, rgba(14, 165, 233, 0.07) 0%, transparent 45%),
        linear-gradient(165deg, #f0f2f6 0%, #e4e7ec 100%);
    color: #111827;
}

.page__header {
    display: flex;
    align-items: center;
    gap: 1rem;
    margin-bottom: 1.5rem;
    max-width: 1120px;
    margin-left: auto;
    margin-right: auto;
}

.page__back {
    flex-shrink: 0;
    width: 2.75rem;
    height: 2.75rem;
    display: flex;
    align-items: center;
    justify-content: center;
    border: 1px solid rgba(255, 255, 255, 0.9);
    border-radius: 9999px;
    background: rgba(255, 255, 255, 0.75);
    color: #374151;
    cursor: pointer;
    box-shadow: 0 4px 14px rgba(15, 23, 42, 0.08);
    transition:
        transform 0.2s ease,
        box-shadow 0.2s ease,
        border-color 0.2s ease;
}

.page__back:hover {
    transform: scale(1.05);
    border-color: rgba(99, 102, 241, 0.35);
    box-shadow: 0 8px 22px rgba(79, 70, 229, 0.15);
}

.page__back svg {
    width: 1.25rem;
    height: 1.25rem;
}

.page__titles {
    min-width: 0;
}

.page__title {
    margin: 0;
    font-size: 1.375rem;
    font-weight: 700;
    letter-spacing: -0.02em;
}

.page__subtitle {
    margin: 0.2rem 0 0;
    font-size: 0.875rem;
    color: #6b7280;
}

.page__grid {
    display: grid;
    grid-template-columns: minmax(0, 1.1fr) minmax(0, 0.95fr);
    gap: clamp(1.25rem, 3vw, 2rem);
    max-width: 1120px;
    margin: 0 auto;
    align-items: start;
}

@media (max-width: 900px) {
    .page__grid {
        grid-template-columns: 1fr;
    }
}

.panel {
    background: rgba(255, 255, 255, 0.78);
    border: 1px solid rgba(255, 255, 255, 0.95);
    border-radius: 1.25rem;
    padding: 1.35rem 1.35rem 1.5rem;
    box-shadow:
        0 1px 2px rgba(15, 23, 42, 0.04),
        0 16px 48px -20px rgba(15, 23, 42, 0.14);
    backdrop-filter: blur(14px);
    -webkit-backdrop-filter: blur(14px);
}

.panel__heading {
    margin: 0 0 1rem;
    font-size: 0.8125rem;
    font-weight: 600;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: #6366f1;
}

.panel__lead {
    margin: -0.5rem 0 1rem;
    font-size: 0.875rem;
    color: #6b7280;
}

.sr-only {
    position: absolute;
    width: 1px;
    height: 1px;
    padding: 0;
    margin: -1px;
    overflow: hidden;
    clip: rect(0, 0, 0, 0);
    white-space: nowrap;
    border: 0;
}

.dropzone {
    position: relative;
    min-height: 320px;
    border-radius: 1rem;
    border: 2px dashed rgba(99, 102, 241, 0.28);
    background: linear-gradient(145deg, rgba(99, 102, 241, 0.04) 0%, rgba(255, 255, 255, 0.5) 100%);
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 0.5rem;
    padding: 1.5rem;
    cursor: pointer;
    transition:
        border-color 0.25s ease,
        background 0.25s ease,
        box-shadow 0.25s ease;
}

.dropzone:hover,
.dropzone--active {
    border-color: rgba(99, 102, 241, 0.55);
    background: linear-gradient(145deg, rgba(99, 102, 241, 0.08) 0%, rgba(255, 255, 255, 0.65) 100%);
    box-shadow: 0 0 0 4px rgba(99, 102, 241, 0.08);
}

.dropzone--has-image {
    padding: 0.75rem;
    cursor: default;
}

.dropzone--has-image:hover {
    box-shadow: none;
}

.preview-img {
    width: 100%;
    max-height: 360px;
    object-fit: contain;
    border-radius: 0.75rem;
    background: repeating-conic-gradient(#f3f4f6 0% 25%, #e5e7eb 0% 50%) 50% / 16px 16px;
}

.preview-meta {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.75rem;
    width: 100%;
    margin-top: 0.75rem;
    padding: 0 0.25rem;
}

.preview-name {
    font-size: 0.8125rem;
    color: #4b5563;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

.preview-replace {
    flex-shrink: 0;
    font-size: 0.8125rem;
    font-weight: 500;
    color: #4f46e5;
    background: transparent;
    border: none;
    cursor: pointer;
    padding: 0.35rem 0.6rem;
    border-radius: 0.5rem;
    transition: background 0.2s ease;
}

.preview-replace:hover {
    background: rgba(99, 102, 241, 0.1);
}

.dropzone__icon {
    width: 3rem;
    height: 3rem;
    color: #818cf8;
}

.dropzone__icon svg {
    width: 100%;
    height: 100%;
}

.dropzone__title {
    margin: 0;
    font-size: 1rem;
    font-weight: 600;
}

.dropzone__hint {
    margin: 0;
    font-size: 0.8125rem;
    color: #6b7280;
    text-align: center;
    max-width: 260px;
}

.feature-list {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 0.65rem;
}

.feature {
    position: relative;
    display: flex;
    align-items: center;
    gap: 0.85rem;
    padding: 0.85rem 1rem;
    border-radius: 0.875rem;
    border: 1px solid rgba(229, 231, 235, 0.95);
    background: rgba(249, 250, 251, 0.65);
    cursor: pointer;
    transition:
        border-color 0.2s ease,
        background 0.2s ease,
        box-shadow 0.2s ease;
}

.feature:hover {
    border-color: rgba(99, 102, 241, 0.35);
    background: rgba(255, 255, 255, 0.9);
}

.feature--checked {
    border-color: rgba(99, 102, 241, 0.55);
    background: linear-gradient(135deg, rgba(238, 242, 255, 0.95) 0%, rgba(255, 255, 255, 0.95) 100%);
    box-shadow: 0 4px 16px rgba(79, 70, 229, 0.1);
}

.feature__input {
    position: absolute;
    opacity: 0;
    pointer-events: none;
}

.feature__icon {
    flex-shrink: 0;
    width: 2.5rem;
    height: 2.5rem;
    display: flex;
    align-items: center;
    justify-content: center;
    border-radius: 0.65rem;
    background: rgba(99, 102, 241, 0.12);
    color: #4f46e5;
}

.feature__icon :deep(svg) {
    width: 1.35rem;
    height: 1.35rem;
}

.feature__text {
    display: flex;
    flex-direction: column;
    gap: 0.15rem;
    min-width: 0;
}

.feature__title {
    font-size: 0.9375rem;
    font-weight: 600;
}

.feature__desc {
    font-size: 0.75rem;
    color: #6b7280;
    line-height: 1.35;
}

.feature__check {
    margin-left: auto;
    width: 1.35rem;
    height: 1.35rem;
    border-radius: 9999px;
    border: 2px solid #d1d5db;
    display: flex;
    align-items: center;
    justify-content: center;
    color: transparent;
    transition:
        border-color 0.2s ease,
        background 0.2s ease,
        color 0.2s ease;
}

.feature__check svg {
    width: 0.75rem;
    height: 0.75rem;
}

.feature--checked .feature__check {
    border-color: #4f46e5;
    background: #4f46e5;
    color: #fff;
}

.sub-options {
    display: flex;
    align-items: center;
    gap: 0.75rem;
    margin-top: 1rem;
    padding: 0.75rem 1rem;
    border-radius: 0.75rem;
    background: rgba(99, 102, 241, 0.06);
    border: 1px solid rgba(99, 102, 241, 0.15);
}

.sub-options__label {
    font-size: 0.8125rem;
    font-weight: 500;
    color: #4b5563;
}

.sub-options__select {
    margin-left: auto;
    padding: 0.4rem 2rem 0.4rem 0.65rem;
    font-size: 0.875rem;
    font-weight: 500;
    border-radius: 0.5rem;
    border: 1px solid rgba(209, 213, 219, 0.95);
    background: #fff;
    color: #111827;
    cursor: pointer;
}

.progress-block {
    margin-top: 1.25rem;
    opacity: 0;
    transform: translateY(6px);
    pointer-events: none;
    transition:
        opacity 0.3s ease,
        transform 0.3s ease;
}

.progress-block--visible {
    opacity: 1;
    transform: translateY(0);
    pointer-events: auto;
}

.progress-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 0.45rem;
}

.progress-label {
    font-size: 0.8125rem;
    font-weight: 500;
    color: #4b5563;
}

.progress-value {
    font-size: 0.8125rem;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
    color: #4f46e5;
}

.progress-track {
    height: 0.5rem;
    border-radius: 9999px;
    background: rgba(229, 231, 235, 0.9);
    overflow: hidden;
}

.progress-fill {
    height: 100%;
    border-radius: inherit;
    background: linear-gradient(90deg, #818cf8 0%, #4f46e5 50%, #6366f1 100%);
    transition: width 0.12s ease-out;
    box-shadow: 0 0 12px rgba(99, 102, 241, 0.45);
}

.btn-primary {
    width: 100%;
    margin-top: 1.25rem;
    padding: 0.85rem 1.25rem;
    font-size: 0.9375rem;
    font-weight: 600;
    color: #fff;
    border: none;
    border-radius: 0.875rem;
    cursor: pointer;
    background: linear-gradient(135deg, #6366f1 0%, #4f46e5 45%, #4338ca 100%);
    box-shadow: 0 10px 28px -8px rgba(79, 70, 229, 0.55);
    transition:
        transform 0.2s ease,
        box-shadow 0.2s ease,
        filter 0.2s ease;
}

.btn-primary:hover:not(:disabled) {
    transform: translateY(-1px);
    box-shadow: 0 14px 36px -8px rgba(79, 70, 229, 0.6);
    filter: brightness(1.03);
}

.btn-primary:active:not(:disabled) {
    transform: translateY(0);
}

.btn-primary:disabled {
    opacity: 0.45;
    cursor: not-allowed;
    box-shadow: none;
}
</style>
