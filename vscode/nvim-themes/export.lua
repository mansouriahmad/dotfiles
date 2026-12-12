-- Dump the highlight groups of several colorschemes to JSON, for build.py.
-- Runs inside a headless nvim with the normal config (so lazy.nvim can load
-- the colorscheme plugins):
--   NVIM_THEMES='[{"name":"nightfox","background":"dark"}]' NVIM_THEMES_OUT=out.json \
--     nvim --headless '+luafile export.lua'

local themes = vim.json.decode(os.getenv('NVIM_THEMES'))
local out = os.getenv('NVIM_THEMES_OUT')

-- Groups build.py reads. Missing ones are fine, it has fallbacks.
local groups = {
  -- editor
  'Normal', 'NormalFloat', 'FloatBorder', 'Pmenu', 'PmenuSel', 'PmenuThumb', 'PmenuMatch',
  'CursorLine', 'CursorLineNr', 'LineNr', 'Visual', 'Search', 'IncSearch', 'CurSearch',
  'MatchParen', 'StatusLine', 'StatusLineNC', 'TabLine', 'TabLineSel', 'TabLineFill',
  'WinSeparator', 'VertSplit', 'Folded', 'NonText', 'Whitespace', 'Directory', 'Title',
  'NvimTreeNormal', 'NeoTreeNormal', 'TelescopeMatching', 'BlinkCmpLabelMatch',
  'DiagnosticError', 'DiagnosticWarn', 'DiagnosticInfo', 'DiagnosticHint', 'DiagnosticOk',
  'DiffAdd', 'DiffDelete', 'DiffChange', 'DiffText', 'Added', 'Changed', 'Removed',
  'GitSignsAdd', 'GitSignsChange', 'GitSignsDelete', 'LspInlayHint', 'LspReferenceText',
  -- syntax
  'Comment', 'Constant', 'String', 'Character', 'Number', 'Boolean', 'Float', 'Identifier',
  'Function', 'Statement', 'Conditional', 'Repeat', 'Label', 'Operator', 'Keyword', 'Exception',
  'PreProc', 'Include', 'Define', 'Macro', 'Type', 'StorageClass', 'Structure', 'Typedef',
  'Special', 'SpecialChar', 'Tag', 'Delimiter', 'Todo', 'Error',
  -- treesitter
  '@variable', '@variable.builtin', '@variable.parameter', '@variable.member', '@property',
  '@constant', '@constant.builtin', '@constant.macro', '@module', '@label',
  '@string', '@string.escape', '@string.regexp', '@string.special', '@character',
  '@number', '@boolean', '@type', '@type.builtin', '@type.definition', '@attribute',
  '@function', '@function.call', '@function.builtin', '@function.method',
  '@function.method.call', '@function.macro', '@constructor',
  '@keyword', '@keyword.function', '@keyword.return', '@keyword.operator', '@keyword.import',
  '@keyword.directive', '@keyword.conditional', '@keyword.repeat', '@keyword.exception',
  '@keyword.modifier', '@keyword.type', '@operator',
  '@punctuation.delimiter', '@punctuation.bracket', '@punctuation.special',
  '@comment', '@tag', '@tag.attribute', '@tag.delimiter',
  '@markup.heading', '@markup.strong', '@markup.italic', '@markup.raw', '@markup.link.url',
  '@markup.list', '@markup.quote',
  -- LSP semantic tokens
  '@lsp.type.class', '@lsp.type.struct', '@lsp.type.enum', '@lsp.type.enumMember',
  '@lsp.type.interface', '@lsp.type.typeParameter', '@lsp.type.concept', '@lsp.type.type',
  '@lsp.type.namespace', '@lsp.type.macro', '@lsp.type.parameter', '@lsp.type.property',
  '@lsp.type.variable', '@lsp.type.function', '@lsp.type.method',
  '@lsp.typemod.function.declaration', '@lsp.typemod.method.declaration',
}

local function hex(n) return n and string.format('#%06x', n) or nil end

-- Effective definition, following links; nil when the group is not set at all.
local function get(name)
  local h = vim.api.nvim_get_hl(0, { name = name, link = false, create = false })
  if next(h) == nil then return nil end
  return {
    fg = hex(h.fg), bg = hex(h.bg), sp = hex(h.sp),
    bold = h.bold or nil, italic = h.italic or nil, underline = h.underline or nil,
    undercurl = h.undercurl or nil, strikethrough = h.strikethrough or nil, reverse = h.reverse or nil,
  }
end

-- The dotfiles config forces background=dark before every colorscheme
-- (nvim/lua/options.lua). Drop that hook here so light variants can load; keep
-- lazy.nvim's own hook, which loads lazy colorscheme plugins on demand.
for _, au in ipairs(vim.api.nvim_get_autocmds({ event = 'ColorSchemePre' })) do
  local src = au.callback and debug.getinfo(au.callback, 'S').source or ''
  if src:match('options%.lua$') then vim.api.nvim_del_autocmd(au.id) end
end

local result = {}
for _, t in ipairs(themes) do
  vim.g.colors_name = nil
  vim.cmd('hi clear')
  for i = 0, 15 do vim.g['terminal_color_' .. i] = nil end
  vim.o.background = t.background

  local ok, err = pcall(vim.cmd.colorscheme, t.name)
  local entry = { name = t.name, background = vim.o.background }
  if ok then
    entry.groups = {}
    for _, g in ipairs(groups) do entry.groups[g] = get(g) end
    entry.terminal = {}
    for i = 0, 15 do entry.terminal[i + 1] = vim.g['terminal_color_' .. i] or vim.NIL end
  else
    entry.error = tostring(err)
  end
  table.insert(result, entry)
end

vim.fn.writefile({ vim.json.encode(result) }, out)
vim.cmd('qa!')
