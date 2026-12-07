import { ref } from 'vue'

// True until the router resolves its very first navigation (session check +
// module list + lazy route chunk). Nothing renders during that window, so
// App.vue shows an app-shell skeleton instead of a blank screen.
export const initialNavigationPending = ref(true)
