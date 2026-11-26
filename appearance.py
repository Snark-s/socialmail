# SPDX-License-Identifier: MPL-2.0
"""Local appearance only. Never writes Windows settings."""
LIGHT=dict(BG='#eef2f5',WHITE='#ffffff',INK='#203041',MUTED='#64748b',BLUE='#245c86',LINE='#d8e1e9',
           BUTTON='#e7edf2',HOVER='#b9d4e7',COMMENT='#f1f5f9',ON='#fefefe',ACCENT='#245d87')
DARK=dict(BG='#10161e',WHITE='#19232e',INK='#e4edf5',MUTED='#aab9c9',BLUE='#326b99',LINE='#334252',
          BUTTON='#293848',HOVER='#3d5369',COMMENT='#202e3c',ON='#fefeff',ACCENT='#91c8f2')
PALETTES={'light':LIGHT,'dark':DARK}
MODES={'system':'Системная','light':'Светлая','dark':'Тёмная'}

def system_mode():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as k:
            return 'light' if winreg.QueryValueEx(k,'AppsUseLightTheme')[0] else 'dark'
    except (ImportError,OSError,ValueError):
        return 'light'

def resolve(mode):
    return mode if mode in PALETTES else system_mode()
