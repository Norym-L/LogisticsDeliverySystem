<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { logout, session } from '@/stores/session'

const router = useRouter()
const route = useRoute()

type NavItem = {
  key: string
  label: string
  group?: string
  to: { name: string; query?: Record<string, string> }
}

const profiles = {
  path: {
    sub: '路径管理台',
    role: '路径管理员',
    auth: true,
    login: 'login',
    nav: [
      { key: 'pending', group: '路径管理', label: '待审批', to: { name: 'pending' } },
      { key: 'lookup', label: '查单', to: { name: 'lookup' } },
      { key: 'postmen', label: '快递员', to: { name: 'postmen' } }
    ] as NavItem[]
  },
  station: {
    sub: '驿站工作台',
    role: '节点管理员',
    auth: true,
    login: 'station-login',
    nav: [
      { key: 'station-inbox', group: '驿站作业', label: '本站待办', to: { name: 'station-inbox' } }
    ] as NavItem[]
  },
  courier: {
    sub: '快递员工作台',
    role: '快递员',
    auth: true,
    login: 'courier-login',
    nav: [
      { key: 'courier-tasks', group: '派送作业', label: '我的任务', to: { name: 'courier-tasks' } }
    ] as NavItem[]
  },
  user: {
    sub: '寄件查询',
    role: '用户',
    auth: false,
    login: 'login',
    nav: [
      { key: 'ship', group: '我要寄件', label: '寄快递', to: { name: 'user-home' } },
      { key: 'lookup', label: '运单查询', to: { name: 'user-home', query: { mode: 'lookup' } } },
      { key: 'stations', group: '服务查询', label: '服务网点', to: { name: 'stations' } }
    ] as NavItem[]
  }
} as const

const profile = computed(() => profiles[(route.meta.shell as keyof typeof profiles) || 'path'])

function homeFor(role: string | undefined) {
  if (role === 'STATION_ADMIN') return '/station'
  if (role === 'POSTMAN') return '/courier'
  if (role === 'PATH_ADMIN') return '/'
  return ''
}

const staffHome = computed(() => homeFor(session.user?.role))
const consoleHome = computed(() => homeFor(
  profile.value.login === 'station-login' ? 'STATION_ADMIN'
    : profile.value.login === 'courier-login' ? 'POSTMAN'
      : 'PATH_ADMIN'
))

function active(item: NavItem) {
  if (item.key === 'ship') return route.name === 'user-home' && route.query.mode !== 'lookup'
  if (item.key === 'lookup' && profile.value.auth === false) {
    return route.name === 'user-order' || (route.name === 'user-home' && route.query.mode === 'lookup')
  }
  return route.name === item.key
}

async function signOut() {
  await logout()
  router.push({ name: profile.value.login })
}
</script>

<template>
  <div class="sf-app" :class="profile.auth ? 'is-staff' : 'is-user'">
    <header class="sf-top" :class="{ 'is-staff': profile.auth }">
      <RouterLink class="sf-brand" :to="profile.auth ? consoleHome : '/user'">
        <span class="sf-mark" aria-hidden="true">通</span>
        <strong>通驿</strong>
        <em v-if="profile.auth" class="sf-portal-tag">管理</em>
      </RouterLink>
      <nav v-if="!profile.auth" class="sf-top-nav" aria-label="用户功能">
        <RouterLink to="/user" :class="{ 'is-on': route.name === 'user-home' && route.query.mode !== 'lookup' }">寄件</RouterLink>
        <RouterLink
          :to="{ name: 'user-home', query: { mode: 'lookup' } }"
          :class="{ 'is-on': route.name === 'user-order' || (route.name === 'user-home' && route.query.mode === 'lookup') }"
        >查件</RouterLink>
        <RouterLink to="/stations" :class="{ 'is-on': route.name === 'stations' }">网点</RouterLink>
      </nav>
      <p v-else class="sf-staff-title">{{ profile.sub }} · {{ profile.role }}</p>
      <div class="sf-top-user">
        <template v-if="profile.auth">
          <span>{{ session.user?.name ?? '未登录' }}</span>
          <RouterLink class="sf-entry" to="/user">用户寄件</RouterLink>
          <button type="button" @click="signOut">退出</button>
        </template>
        <RouterLink v-else-if="staffHome" class="sf-entry" :to="staffHome">返回管理台</RouterLink>
        <RouterLink v-else class="sf-entry sf-entry-admin" to="/login">管理员入口</RouterLink>
      </div>
    </header>

    <div class="sf-frame">
      <aside class="sf-side">
        <nav aria-label="功能">
          <template v-for="item in profile.nav" :key="item.key">
            <div v-if="item.group" class="sf-group">{{ item.group }}</div>
            <RouterLink :to="item.to" class="sf-item" :class="{ 'is-on': active(item) }">
              {{ item.label }}
            </RouterLink>
          </template>
        </nav>
        <p class="sf-side-note">{{ profile.sub }}</p>
      </aside>
      <main class="sf-main" tabindex="-1">
        <RouterView />
      </main>
    </div>
  </div>
</template>
