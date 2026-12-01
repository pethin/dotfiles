-- Managed by chezmoi.
-- See https://wezfurlong.org/wezterm/

local wezterm = require 'wezterm'

-- This table will hold the configuration.
local config = {}

-- In newer versions of wezterm, use the config_builder which will
-- help provide clearer error messages
if wezterm.config_builder then
  config = wezterm.config_builder()
end

config.initial_cols = 120
config.initial_rows = 30

config.font = wezterm.font("JetBrains Mono")
config.color_scheme = "tokyonight-storm"

config.enable_kitty_keyboard = true

config.unix_domains = {
  {
    name = 'unix',
  },
}

-- This causes `wezterm` to act as though it was started as
-- `wezterm connect unix` by default, connecting to the unix
-- domain on startup.
config.default_gui_startup_args = { 'connect', 'unix' }

return config
