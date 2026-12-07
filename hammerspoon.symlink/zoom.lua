-- zoom.lua — 右鍵長按：以游標為中心平滑放大，畫面延遲追隨滑鼠（教學 Demo 用）
-- 短按右鍵：照常右鍵選單（放開時重送一次右鍵點擊）。
-- 放大的是按下當下的畫面快照（靜態），需要 Hammerspoon 有「螢幕錄製」權限。
-- ⌃⌥⌘Z 開／關此功能。
local eventtap = hs.eventtap
local types = eventtap.event.types
local props = eventtap.event.properties

local cfg = {
	zoom = 2.5,       -- 放大倍率
	holdDelay = 0.30, -- 按住多久才放大（秒）
	follow = 0.10,    -- 追隨速度：每格追上距離的比例（越小越「慢慢跟上」）
	zoomEase = 0.16,  -- 放大／縮回的平滑度（越小越柔）
	fps = 60,
}
local MAGIC = 0x5A4F4F4D -- 標記我們自己重送的右鍵事件

local enabled = true
local holdTimer, animTimer, canvas
local frame, downPt
local active, closing = false, false
local z, cur, target = 1, { x = 0, y = 0 }, { x = 0, y = 0 }

local function screenAt(pt)
	for _, s in ipairs(hs.screen.allScreens()) do
		local f = s:fullFrame()
		if pt.x >= f.x and pt.x < f.x + f.w and pt.y >= f.y and pt.y < f.y + f.h then
			return s
		end
	end
	return hs.screen.mainScreen()
end

local function rel(pt)
	return {
		x = math.min(math.max(pt.x - frame.x, 0), frame.w),
		y = math.min(math.max(pt.y - frame.y, 0), frame.h),
	}
end

local function teardown()
	if animTimer then animTimer:stop(); animTimer = nil end
	if canvas then canvas:delete(); canvas = nil end
	active, closing, z = false, false, 1
end

local function step()
	local zTarget = closing and 1 or cfg.zoom
	z = z + (zTarget - z) * cfg.zoomEase
	cur.x = cur.x + (target.x - cur.x) * cfg.follow
	cur.y = cur.y + (target.y - cur.y) * cfg.follow
	-- 錨定縮放：內容中的 cur 點會出現在螢幕的 cur 位置，滑到邊緣就看得到邊緣
	canvas[1].frame = {
		x = cur.x * (1 - z), y = cur.y * (1 - z),
		w = frame.w * z, h = frame.h * z,
	}
	if closing and math.abs(z - 1) < 0.005 then teardown() end
end

local function startZoom()
	holdTimer = nil
	local screen = screenAt(downPt)
	local img = screen:snapshot()
	if not img then return end
	frame = screen:fullFrame()
	cur = rel(hs.mouse.absolutePosition())
	target = { x = cur.x, y = cur.y }
	z = 1
	canvas = hs.canvas.new(frame)
	canvas:level(hs.canvas.windowLevels.overlay + 1)
	canvas:behavior({ "canJoinAllSpaces", "stationary", "ignoresCycle" })
	canvas[1] = {
		type = "image", image = img, imageScaling = "scaleToFit",
		frame = { x = 0, y = 0, w = frame.w, h = frame.h },
	}
	canvas:show()
	active, closing = true, false
	animTimer = hs.timer.doEvery(1 / cfg.fps, step)
end

local function replayRightClick(pt)
	for _, t in ipairs({ types.rightMouseDown, types.rightMouseUp }) do
		local e = eventtap.event.newMouseEvent(t, pt)
		e:setProperty(props.eventSourceUserData, MAGIC)
		e:post()
	end
end

ZoomTap = eventtap.new(
	{ types.rightMouseDown, types.rightMouseUp, types.rightMouseDragged },
	function(e)
		if e:getProperty(props.eventSourceUserData) == MAGIC then return false end
		local t = e:getType()

		if t == types.rightMouseDown then
			if not enabled then return false end
			if canvas then teardown() end
			downPt = e:location()
			holdTimer = hs.timer.doAfter(cfg.holdDelay, startZoom)
			return true -- 先攔住，看是短按還是長按

		elseif t == types.rightMouseUp then
			if holdTimer then -- 短按：還原成一般右鍵
				holdTimer:stop(); holdTimer = nil
				replayRightClick(downPt)
				return true
			end
			if active then closing = true; return true end
			return false

		else -- rightMouseDragged
			if active and not closing then
				target = rel(e:location())
				return true
			end
			return holdTimer ~= nil
		end
	end
):start()

hs.hotkey.bind({ "ctrl", "alt", "cmd" }, "Z", function()
	enabled = not enabled
	if not enabled then
		if holdTimer then holdTimer:stop(); holdTimer = nil end
		teardown()
	end
	hs.alert.show(enabled and "🔍 Zoom 開" or "Zoom 關", 0.8)
end)

return ZoomTap
