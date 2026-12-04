(() => {
  let preference = 'dark'
  try {
    const saved = localStorage.getItem('skillion.theme')
    if (saved === 'light' || saved === 'dark' || saved === 'system') preference = saved
  } catch {
    // The page still renders when browser storage is unavailable.
  }
  const theme = preference === 'system'
    ? (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')
    : preference
  document.documentElement.dataset.themePreference = preference
  document.documentElement.dataset.theme = theme
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', theme === 'dark' ? '#0b0f19' : '#f3f5f0')
})()
