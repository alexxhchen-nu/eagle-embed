package main

import "fmt"

// The plugin speaks the language of Windows (English, Simplified and Traditional Chinese, Japanese), the same four
// languages as the Eagle plugin. EAGLE_EMBED_LANG (en, zh_CN, zh_TW, ja_JP) overrides it. Text that comes from the
// search service itself (error details) stays in the service's language.

var lang = "en"

// osLangID is the Windows UI language id; tests replace it so results do not depend on the machine.
var osLangID = uiLangID

// pickLang chooses a supported language from the override, else from a Windows language id.
func pickLang(override string, id uint16) string {
	if _, ok := messages[override]; ok {
		return override
	}
	switch id & 0x3ff { // primary language
	case 0x04: // Chinese: Traditional for Taiwan, Hong Kong and Macao, Simplified otherwise
		switch id {
		case 0x0404, 0x0c04, 0x1404:
			return "zh_TW"
		}
		return "zh_CN"
	case 0x11:
		return "ja_JP"
	}
	return "en"
}

func setLang(env func(string) string) { lang = pickLang(env("EAGLE_EMBED_LANG"), osLangID()) }

// tr returns the message for key in the current language, falling back to English.
func tr(key string, args ...any) string {
	s, ok := messages[lang][key]
	if !ok {
		s = messages["en"][key]
	}
	if len(args) > 0 {
		return fmt.Sprintf(s, args...)
	}
	return s
}

var messages = map[string]map[string]string{
	"en": {
		"hint.title":      "Describe the image you want",
		"hint.sub":        "Any language. Or: es like <part of an item name>",
		"down.title":      "The search service is not running",
		"down.sub":        "Press Enter to start it (opens the setup guide if it was never installed)",
		"many.sub":        "Type more of the name",
		"many.match":      "matches your text",
		"empty.title":     "Nothing is indexed yet",
		"embedfail.title": "The embedding service failed",
		"failed.title":    "Search failed",
		"nothing.title":   "Nothing found",
		"hit.sub":         "%d%% similar - Enter opens it in Eagle, Shift+Enter for more",
		"ctx.copyname":    "Copy name",
		"ctx.copylink":    "Copy Eagle link",
		"badsetting":      "Bad setting",
		"notjson":         "the service sent a reply that is not JSON (HTTP %d)",
	},
	"zh_CN": {
		"hint.title":      "描述你想找的图片",
		"hint.sub":        "任何语言都行。或者：es like <图片名的一部分>",
		"down.title":      "搜索服务没有运行",
		"down.sub":        "按回车启动（如果还没安装过，会打开安装说明）",
		"many.sub":        "再多输入一些名称",
		"many.match":      "与你输入的文字匹配",
		"empty.title":     "还没有建立索引",
		"embedfail.title": "嵌入服务出错",
		"failed.title":    "搜索失败",
		"nothing.title":   "没有找到",
		"hit.sub":         "相似度 %d%% - 回车在 Eagle 中打开，Shift+回车查看更多",
		"ctx.copyname":    "复制名称",
		"ctx.copylink":    "复制 Eagle 链接",
		"badsetting":      "设置有误",
		"notjson":         "服务返回的内容不是 JSON（HTTP %d）",
	},
	"zh_TW": {
		"hint.title":      "描述你想找的圖片",
		"hint.sub":        "任何語言都可以。或者：es like <圖片名稱的一部分>",
		"down.title":      "搜尋服務沒有執行",
		"down.sub":        "按 Enter 啟動（如果還沒安裝過，會開啟安裝說明）",
		"many.sub":        "再多輸入一些名稱",
		"many.match":      "與你輸入的文字相符",
		"empty.title":     "尚未建立索引",
		"embedfail.title": "嵌入服務發生錯誤",
		"failed.title":    "搜尋失敗",
		"nothing.title":   "找不到結果",
		"hit.sub":         "相似度 %d%% - Enter 在 Eagle 中開啟，Shift+Enter 查看更多",
		"ctx.copyname":    "複製名稱",
		"ctx.copylink":    "複製 Eagle 連結",
		"badsetting":      "設定有誤",
		"notjson":         "服務回傳的內容不是 JSON（HTTP %d）",
	},
	"ja_JP": {
		"hint.title":      "探したい画像を説明してください",
		"hint.sub":        "どの言語でも OK。または: es like <アイテム名の一部>",
		"down.title":      "検索サービスが起動していません",
		"down.sub":        "Enter で起動（未インストールの場合はセットアップ手順を開きます）",
		"many.sub":        "名前をもう少し入力してください",
		"many.match":      "入力した文字に一致",
		"empty.title":     "まだインデックスがありません",
		"embedfail.title": "埋め込みサービスでエラーが発生しました",
		"failed.title":    "検索に失敗しました",
		"nothing.title":   "見つかりませんでした",
		"hit.sub":         "類似度 %d%% - Enter で Eagle で開く、Shift+Enter でその他",
		"ctx.copyname":    "名前をコピー",
		"ctx.copylink":    "Eagle リンクをコピー",
		"badsetting":      "設定が正しくありません",
		"notjson":         "サービスの応答が JSON ではありません（HTTP %d）",
	},
}
