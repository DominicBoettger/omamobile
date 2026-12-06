-- Pixel 10 Pro Fold (rango): llvmpipe CPU compositing settings.
-- Disabling Hyprland color management avoids CPU shader overhead on 2152x2076 frames.
hl.config({
  render = {
    cm_enabled = false,
  },
  decoration = {
    blur = { enabled = false },
    shadow = { enabled = false },
  },
  animations = {
    enabled = false,
  },
  misc = {
    disable_hyprland_logo = true,
    disable_splash_rendering = true,
  },
})

-- phone.lua loads this hook for both new and existing user profiles.
if os.getenv("OMAMOBILE_RANGO_REFRESH") == "adaptive" and not rango_refresh_idle then
  dofile("/usr/share/omamobile/hypr/rango-monitors.lua")
end
