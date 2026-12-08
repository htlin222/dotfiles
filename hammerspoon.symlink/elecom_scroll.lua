local eventtap = hs.eventtap
local properties = eventtap.event.properties
local types = eventtap.event.types
local mouseAssistant = "jp.co.elecom.MouseAssistant"
local buttonStep = 20   -- MouseAssistant 每次送出的捲動量（px）
local scrollStep = 80   -- 每按一下想捲的總距離（px）（原 160，減半）

-- ── 平滑捲動（ease-in / ease-out）──────────────────────────────
-- 攔下 MouseAssistant 的整段捲動，改由這裡用 ~120Hz 分小步送出：
--   ease-out：每格只走「剩餘距離」的一部分，越接近終點越慢
--   ease-in ：實際速度往目標速度慢慢靠近，起步不會突兀
-- 按住不放時距離會累加，速度保持連續。
local frameInterval = 1 / 120
local decay = 0.10   -- ease-out：每格走剩餘距離的比例（越大越快停）
local accel = 0.22   -- ease-in ：速度追上目標的比例（越小起步越柔）

local remaining, velocity = 0, 0
local animator

local function sign(x) return x > 0 and 1 or (x < 0 and -1 or 0) end

local function frame()
	local target = remaining * decay
	velocity = velocity + (target - velocity) * accel
	local step = math.floor(math.abs(velocity) + 0.5) * sign(velocity)
	if step == 0 and math.abs(remaining) >= 1 then step = sign(remaining) end
	if math.abs(step) > math.abs(remaining) then step = remaining end

	if step ~= 0 then
		eventtap.event.newScrollEvent({ 0, step }, {}, "pixel"):post()
		remaining = remaining - step
	end

	if math.abs(remaining) < 1 then
		remaining, velocity = 0, 0
		animator:stop()
		animator = nil
	end
end

local function smoothScroll(event)
	local pixels = event:getProperty(properties.scrollWheelEventPointDeltaAxis1)
	if math.abs(pixels) ~= buttonStep
		or event:getProperty(properties.scrollWheelEventPointDeltaAxis2) ~= 0 then
		return false
	end

	local pid = event:getProperty(properties.eventSourceUnixProcessID)
	local app = pid > 0 and hs.application.applicationForPID(pid)
	if not app or app:bundleID() ~= mouseAssistant then
		return false
	end

	-- 反方向就重新起算，避免先把舊方向捲完
	if sign(remaining) ~= 0 and sign(remaining) ~= sign(pixels) then
		remaining, velocity = 0, 0
	end
	remaining = remaining + pixels * (scrollStep / buttonStep)
	if not animator then
		animator = hs.timer.doEvery(frameInterval, frame)
	end
	return true -- 吃掉原始事件，改由 frame() 送出
end

-- ── 側鍵不要變成「上一頁／下一頁」──────────────────────────────
-- ELECOM 軌跡球的上下鍵在硬體上是滑鼠第 4、5 鍵（buttonNumber 3、4）。
-- MouseAssistant 會把它們轉成捲動，但原始的按鍵事件仍會漏到 App；
-- Chromium/Electron（Claude App、Brave、VS Code）會把它當成「上一頁／下一頁」。
local sideButtons = { [3] = true, [4] = true }

local function swallowSideButtons(event)
	local button = event:getProperty(properties.mouseEventButtonNumber)
	return sideButtons[button] == true
end

ElecomSideButtonBlocker = eventtap.new(
	{ types.otherMouseDown, types.otherMouseUp, types.otherMouseDragged },
	swallowSideButtons
):start()

ElecomSmoothScroll = eventtap.new({ types.scrollWheel }, smoothScroll):start()
return ElecomSmoothScroll
