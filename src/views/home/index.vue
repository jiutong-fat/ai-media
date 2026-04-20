<template>
    <div class="home">
        <div class="home__grid">
            <RouterLink to="/image" class="nav-card" aria-label="进入图片功能">
                <span class="nav-card__shine" aria-hidden="true" />
                <span class="nav-card__icon nav-card__icon--image" aria-hidden="true">
                    <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                        <path d="M4 7a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7Z"
                            stroke="currentColor" stroke-width="1.5" />
                        <circle cx="9" cy="10" r="1.5" fill="currentColor" />
                        <path d="m4 16 4.5-4.5a1 1 0 0 1 1.41 0L15 17" stroke="currentColor" stroke-width="1.5"
                            stroke-linecap="round" />
                        <path d="m14 14 2-2 4 4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
                    </svg>
                </span>
                <span class="nav-card__title">图片</span>
                <span class="nav-card__sub">Image</span>
            </RouterLink>

            <RouterLink to="/video" class="nav-card" aria-label="进入视频功能">
                <span class="nav-card__shine" aria-hidden="true" />
                <span class="nav-card__icon nav-card__icon--video" aria-hidden="true">
                    <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                        <path d="M4 7a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7Z"
                            stroke="currentColor" stroke-width="1.5" />
                        <path d="m15 10 4-2v8l-4-2v-4Z" stroke="currentColor" stroke-width="1.5"
                            stroke-linejoin="round" />
                    </svg>
                </span>
                <span class="nav-card__title">视频</span>
                <span class="nav-card__sub">Video</span>
            </RouterLink>
        </div>
    </div>
</template>

<script setup lang="ts">
import { RouterLink } from "vue-router";
</script>

<style scoped>
.home {
    width: 100%;
    min-height: 100%;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: clamp(1.5rem, 4vw, 3rem);
    background:
        radial-gradient(120% 80% at 50% 0%, rgba(99, 102, 241, 0.08) 0%, transparent 55%),
        radial-gradient(90% 60% at 100% 100%, rgba(14, 165, 233, 0.06) 0%, transparent 50%),
        linear-gradient(180deg, #f3f4f6 0%, #e8eaef 100%);
}

.home__grid {
    width: 100%;
    max-width: 880px;
    display: flex;
    flex-wrap: wrap;
    gap: clamp(1.5rem, 4vw, 2.75rem);
    justify-content: center;
    align-items: stretch;
}

.nav-card {
    position: relative;
    flex: 1 1 280px;
    max-width: 380px;
    min-height: 300px;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 0.75rem;
    padding: 2rem 1.5rem;
    text-decoration: none;
    color: #111827;
    background: rgba(255, 255, 255, 0.72);
    border: 1px solid rgba(255, 255, 255, 0.85);
    border-radius: 1.25rem;
    box-shadow:
        0 1px 2px rgba(15, 23, 42, 0.04),
        0 12px 40px -12px rgba(15, 23, 42, 0.12);
    backdrop-filter: blur(12px);
    -webkit-backdrop-filter: blur(12px);
    overflow: hidden;
    cursor: pointer;
    transition:
        transform 0.45s cubic-bezier(0.34, 1.3, 0.64, 1),
        box-shadow 0.45s ease,
        border-color 0.35s ease,
        background 0.35s ease;
}

.nav-card__shine {
    position: absolute;
    inset: -40%;
    background: linear-gradient(125deg,
            transparent 35%,
            rgba(255, 255, 255, 0.55) 48%,
            rgba(255, 255, 255, 0.1) 52%,
            transparent 65%);
    transform: translateX(-100%) rotate(12deg);
    transition: transform 0.7s ease;
    pointer-events: none;
}

.nav-card:hover .nav-card__shine,
.nav-card:focus-visible .nav-card__shine {
    transform: translateX(100%) rotate(12deg);
}

.nav-card:hover,
.nav-card:focus-visible {
    transform: translateY(-10px) scale(1.02);
    border-color: rgba(99, 102, 241, 0.35);
    background: rgba(255, 255, 255, 0.9);
    box-shadow:
        0 4px 6px rgba(15, 23, 42, 0.05),
        0 28px 56px -16px rgba(79, 70, 229, 0.22),
        0 0 0 1px rgba(99, 102, 241, 0.12);
    outline: none;
}

.nav-card:active {
    transform: translateY(-4px) scale(1.01);
    transition-duration: 0.15s;
}

.nav-card__icon {
    width: 4.5rem;
    height: 4.5rem;
    display: flex;
    align-items: center;
    justify-content: center;
    border-radius: 1rem;
    margin-bottom: 0.25rem;
    transition:
        transform 0.45s cubic-bezier(0.34, 1.3, 0.64, 1),
        background 0.35s ease,
        color 0.35s ease;
}

.nav-card__icon svg {
    width: 2.25rem;
    height: 2.25rem;
}

.nav-card__icon--image {
    color: #4f46e5;
    background: linear-gradient(145deg, rgba(99, 102, 241, 0.15) 0%, rgba(129, 140, 248, 0.08) 100%);
}

.nav-card__icon--video {
    color: #0284c7;
    background: linear-gradient(145deg, rgba(14, 165, 233, 0.18) 0%, rgba(56, 189, 248, 0.08) 100%);
}

.nav-card:hover .nav-card__icon,
.nav-card:focus-visible .nav-card__icon {
    transform: scale(1.08) translateY(-2px);
}

.nav-card:hover .nav-card__icon--image,
.nav-card:focus-visible .nav-card__icon--image {
    color: #4338ca;
    background: linear-gradient(145deg, rgba(99, 102, 241, 0.28) 0%, rgba(165, 180, 252, 0.15) 100%);
}

.nav-card:hover .nav-card__icon--video,
.nav-card:focus-visible .nav-card__icon--video {
    color: #0369a1;
    background: linear-gradient(145deg, rgba(14, 165, 233, 0.3) 0%, rgba(125, 211, 252, 0.15) 100%);
}

.nav-card__title {
    font-size: 1.5rem;
    font-weight: 600;
    letter-spacing: 0.02em;
}

.nav-card__sub {
    font-size: 0.8125rem;
    font-weight: 500;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: #6b7280;
    transition: color 0.35s ease;
}

.nav-card:hover .nav-card__sub,
.nav-card:focus-visible .nav-card__sub {
    color: #4b5563;
}
</style>
