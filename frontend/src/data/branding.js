import { computed } from 'vue'
import { useCall } from 'frappe-ui'
import { currentTheme } from './theme.js'

export const brandingResource = useCall({
  url: '/api/v2/method/budget_mis.api.branding.get_app_branding',
  method: 'GET',
  cacheKey: 'annual-budget-app-branding',
})

// app-logo-light.png / app-logo-dark.png are the full horizontal lockup
// (icon mark + "Azim Premji Foundation" wordmark) - the wordmark is dark
// text in the light variant and white text in the dark variant, so unlike
// the old single-asset icon mark this pair must switch with the theme or
// the wordmark goes illegible against its surface.
export const defaultAppIcon = computed(() =>
  currentTheme.value === 'dark'
    ? `${import.meta.env.BASE_URL}app-logo-dark.png`
    : `${import.meta.env.BASE_URL}app-logo-light.png`
)
