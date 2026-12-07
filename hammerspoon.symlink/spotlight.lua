-- spotlight.lua — 左鍵按住時，游標周圍出現羽化亮圈、外圍變暗（教學 Demo 用）
-- 短按不觸發：按住超過 holdDelay 秒才出現；放開即淡出。
-- ⌃⌥⌘F 開／關此功能。
local eventtap = hs.eventtap
local types = eventtap.event.types

local cfg = {
	radius = 300,      -- 亮圈外緣半徑（pt，含羽化帶）
	core = 0.10,       -- 完全清楚的核心佔半徑比例；其餘都是羽化帶
	dimAlpha = 0.35,   -- 外圍變暗程度 0~1
	holdDelay = 0.25,  -- 按住多久才出現（秒）
	fadeIn = 0.15,
	fadeOut = 0.20,
}

-- 由中心往外：核心完全清楚，之後用 smoothstep 漸暗 → 寬而柔的羽化邊緣
-- 注意：NSGradient 的 radial 漸層半徑是「外框對角線的一半」= 圓半徑 × √2，
-- 圓的邊緣只落在漸層的 70.7% 處。所以要用 d = t × √2 換算回圓的半徑，
-- 讓 alpha 在圓邊緣（d = 1）之前就降到 0，否則邊緣會被硬切。
local featherStops = {}
do
	local n = 64
	for i = 0, n - 1 do
		local d = (i / (n - 1)) * math.sqrt(2)
		local u = math.min(1, math.max(0, (d - cfg.core) / (1 - cfg.core)))
		featherStops[i + 1] = 1 - u * u * u * (u * (u * 6 - 15) + 10) -- smootherstep：兩端更平，無明顯分界
	end
end

local enabled = true
local canvas, holdTimer, visible = nil, nil, false

local function screenFrameAt(pt)
	for _, s in ipairs(hs.screen.allScreens()) do
		local f = s:fullFrame()
		if pt.x >= f.x and pt.x < f.x + f.w and pt.y >= f.y and pt.y < f.y + f.h then
			return f
		end
	end
	return hs.screen.mainScreen():fullFrame()
end

local function holeColors()
	local colors = {}
	for i, a in ipairs(featherStops) do
		colors[i] = { white = 0, alpha = a }
	end
	return colors
end

local function build(frame)
	if canvas then canvas:delete() end
	canvas = hs.canvas.new(frame)
	canvas:level(hs.canvas.windowLevels.overlay)
	canvas:behavior({ "canJoinAllSpaces", "stationary", "ignoresCycle" })
	canvas[1] = {
		type = "rectangle", action = "fill",
		fillColor = { white = 0, alpha = cfg.dimAlpha },
	}
	canvas[2] = {
		id = "hole", type = "circle", action = "fill",
		radius = cfg.radius,
		center = { x = 0, y = 0 },
		fillGradient = "radial",
		fillGradientColors = holeColors(),
		compositeRule = "destinationOut",
	}
end

local function moveTo(pt)
	if not canvas then return end
	local f = canvas:frame()
	if pt.x < f.x or pt.x >= f.x + f.w or pt.y < f.y or pt.y >= f.y + f.h then
		build(screenFrameAt(pt)) -- 拖到另一台螢幕
		canvas:show()
		f = canvas:frame()
	end
	canvas.hole.center = { x = pt.x - f.x, y = pt.y - f.y }
end

local function show()
	local pt = hs.mouse.absolutePosition()
	build(screenFrameAt(pt))
	moveTo(pt)
	canvas:show(cfg.fadeIn)
	visible = true
end

local function hide()
	if holdTimer then holdTimer:stop(); holdTimer = nil end
	if canvas and visible then
		local c = canvas
		canvas = nil
		c:hide(cfg.fadeOut)
		hs.timer.doAfter(cfg.fadeOut + 0.05, function() c:delete() end)
	end
	visible = false
end

SpotlightTap = eventtap.new(
	{ types.leftMouseDown, types.leftMouseUp, types.leftMouseDragged },
	function(e)
		if not enabled then return false end
		local t = e:getType()
		if t == types.leftMouseDown then
			hide()
			holdTimer = hs.timer.doAfter(cfg.holdDelay, show)
		elseif t == types.leftMouseUp then
			hide()
		elseif visible then
			moveTo(e:location())
		end
		return false -- 不影響原本的點擊／拖曳
	end
):start()

hs.hotkey.bind({ "ctrl", "alt", "cmd" }, "F", function()
	enabled = not enabled
	if not enabled then hide() end
	hs.alert.show(enabled and "🔦 Spotlight 開" or "Spotlight 關", 0.8)
end)

return SpotlightTap
