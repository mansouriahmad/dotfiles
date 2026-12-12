-- Keep DAP breakpoints (with conditions, hit counts and log messages) across
-- Neovim restarts, like VS Code does.
--
-- Everything lives in one JSON file keyed by file URI, so each project's
-- breakpoints come back when you open its files again. Saving merges into the
-- file: only buffers that are loaded right now are updated, so breakpoints in
-- files you didn't open this session are left alone.
--
-- setup() runs at startup (from the nvim-dap spec's `init`). nvim-dap itself is
-- only loaded when a file you open actually has saved breakpoints.

local M = {}

local file = vim.fn.stdpath("data") .. "/dap_breakpoints.json"
local restoring = false

local function read()
  local f = io.open(file, "r")
  if not f then return {} end
  local content = f:read("a")
  f:close()
  local ok, data = pcall(vim.json.decode, content)
  return (ok and type(data) == "table") and data or {}
end

local function write(data)
  local f = io.open(file, "w")
  if not f then return end
  f:write(vim.json.encode(data))
  f:close()
end

local function is_file_buf(bufnr)
  return vim.api.nvim_buf_is_loaded(bufnr)
    and vim.bo[bufnr].buftype == ""
    and vim.api.nvim_buf_get_name(bufnr) ~= ""
end

function M.save()
  -- Nothing to save if nvim-dap never loaded (no breakpoints were touched).
  if not package.loaded["dap.breakpoints"] then return end
  local current = require("dap.breakpoints").get()
  local data = read()
  for _, bufnr in ipairs(vim.api.nvim_list_bufs()) do
    if is_file_buf(bufnr) then
      local entries = {}
      for _, bp in ipairs(current[bufnr] or {}) do
        table.insert(entries, {
          line = bp.line,
          condition = bp.condition,
          hit_condition = bp.hitCondition,
          log_message = bp.logMessage,
        })
      end
      data[vim.uri_from_bufnr(bufnr)] = #entries > 0 and entries or nil
    end
  end
  write(data)
end

-- Save shortly after a change; several quick changes cause one write.
local timer
function M.schedule_save()
  if restoring then return end
  timer = timer or vim.uv.new_timer()
  timer:stop()
  timer:start(200, 0, vim.schedule_wrap(M.save))
end

function M.restore(bufnr)
  local saved = read()[vim.uri_from_bufnr(bufnr)]
  if not saved or #saved == 0 then return end
  local breakpoints = require("dap.breakpoints") -- loads nvim-dap if needed
  local line_count = vim.api.nvim_buf_line_count(bufnr)
  restoring = true
  for _, bp in ipairs(saved) do
    if bp.line and bp.line <= line_count then
      breakpoints.set({
        condition = bp.condition,
        hitCondition = bp.hit_condition,
        logMessage = bp.log_message,
      }, bufnr, bp.line)
    end
  end
  restoring = false
end

-- Called from the nvim-dap config: save whenever breakpoints change, however
-- they were changed (keymaps, dap-ui panel, clear all).
function M.track_changes()
  local breakpoints = require("dap.breakpoints")
  for _, fn in ipairs({ "toggle", "remove", "remove_by_id", "clear" }) do
    local orig = breakpoints[fn]
    breakpoints[fn] = function(...)
      local result = orig(...)
      M.schedule_save()
      return result
    end
  end
end

function M.setup()
  local group = vim.api.nvim_create_augroup("DapPersistBreakpoints", { clear = true })
  vim.api.nvim_create_autocmd("BufReadPost", {
    group = group,
    callback = function(args)
      if is_file_buf(args.buf) then M.restore(args.buf) end
    end,
  })
  -- Breakpoints move with the text as you edit, so save their new lines.
  vim.api.nvim_create_autocmd({ "BufWritePost", "VimLeavePre" }, {
    group = group,
    callback = M.save,
  })
end

return M
