"""Public search templates and local, bilingual task vocabulary.

Only these reviewed, constant templates may enter the public search rotation.
Local vocabulary learned from repository tags affects ordering only.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Topic:
    title: str
    requests: str
    projects: str
    query: str
    domain: str = "PRODUCTIVITY"


RESEARCH = "RESEARCH_LEARNING"
ASSISTANTS = "AI_AGENT"
GENERAL = "GENERAL"

TOPICS = {
    "interface": Topic("让界面更好用", r"界面|交互|可读性|可视性|排版优化|前端设计|网页设计|\bui\b",
                       r"accessibility|web design|design system|user interface|usability|frontend|ui design|界面|交互|网页组件|网页设计|网页样稿",
                       "topic:accessibility frontend"),
    "isolation": Topic("排查运行环境", r"docker|wsl2?|容器|隔离环境|试用环境|启动失败|环境报错",
                       r"docker|containers?|wsl2?|sandbox|容器|隔离运行", "topic:docker diagnostics", GENERAL),
    "assistants": Topic("让多个助手协作", r"多智能体|多助手|多个.{0,6}(?:ai|助手)|群聊|multi[- ]?agent",
                        r"multi[- ]?agent|agent coordination|agent collaboration|多智能体", "multi-agent collaboration", ASSISTANTS),
    "history": Topic("从对话整理需求", r"聊天记录|对话记录|最近.{0,6}对话|对话.{0,10}需求|跨对话|长期记忆|上下文管理",
                     r"agent memory|long.term memory|chat history|conversation memory|context management|会话记忆|对话记录|长对话|多次对话|跨对话|对话.{0,7}保存",
                     "agent memory local", ASSISTANTS),
    "workflow": Topic("自动处理重复操作", r"批量操作|重复操作|自动化操作|批量处理|桌面自动化|浏览器自动化|自动点击|自动操作",
                      r"desktop automation|browser automation|robotic process|batch processing|自动化操作|批量处理",
                      "desktop automation"),
    "software": Topic("管理本机工具和插件", r"技能库|工具维护|插件管理|安装.{0,5}(?:软件|插件|技能|工具)|清理.{0,6}(?:软件|环境|插件)|技能维护|技能包|工具去重|skills? 管理",
                      r"skill manager|plugin manager|package manager|software inventory|manage skills|plugin management|插件管理|技能管理",
                      "plugin manager local"),
    "extensions": Topic("开发游戏插件", r"游戏插件|游戏自动化|游戏模组|模组开发|bepinex|游戏开发|游戏.{0,7}(?:插件|mod)",
                        r"game mod|game plug.?in|modding|bepinex|unity plugin|游戏模组|游戏插件|游戏.{0,8}扩展", "topic:modding game", GENERAL),
    "testing": Topic("排查代码和自动测试问题", r"单元测试|自动测试|代码审查|测试失败|持续集成|github actions|修复.{0,6}报错|排查.{0,8}故障",
                     r"unit testing|integration tests?|code review|test automation|continuous integration|github actions|自动测试|代码审查",
                     "topic:testing code review"),
    "writing": Topic("写论文和修改文章", r"论文|文献综述|学术写作|修改文章|改写文章|润色|降重|写作|文风",
                     r"academic writing|scientific writing|writing assistant|manuscript|writing tools|学术写作|论文写作",
                     "academic writing tool", RESEARCH),
    "citations": Topic("查论文和核对引用", r"参考文献|找文献|查文献|检索论文|查论文|论文检索|查重|核对引用|引文|文献管理|zotero",
                       r"bibliography|citations?|zotero|literature search|paper search|scholar|文献检索|引用核对",
                       "literature search citations", RESEARCH),
    "tutoring": Topic("复习课程和解题", r"复习|课程速成|教材|期末|解题|考试|知识点|练习题|课后题|教学辅导|讲题|背单词|错题|记忆卡片|flashcards?|study guide",
                      r"study guide|flashcards?|spaced repetition|learning assistant|tutor|problem solving|quiz|学习助手|复习|学习计划|解题|习题|练习题|课程学习",
                      "study flashcards", RESEARCH),
    "science": Topic("学化工、做计算", r"化工|化学工程|化学反应|热力学|传热|传质|物料衡算",
                     r"scientific computing|engineering calculator|thermodynamics|chemical engineering|化工计算|热力学",
                     "chemical engineering calculations", RESEARCH),
    "documents": Topic("读取和整理文档", r"\bpdf\b|扫描件|提取文字|识别文字|提取表格|文档转换|文档排版|格式转换|\bdocx\b|word文档|文字识别|\bocr\b|(?:照片|截图|图片).{0,8}(?:识字|文字|转成表格|提取表格)|(?:讲义|文档).{0,5}(?:合并|转成)|合并.{0,5}(?:讲义|文档)",
                       r"\bpdf\b|\bocr\b|\bdocx\b|document pars|document extraction|document conversion|文档转换|文字识别|识别文字|扫描版文档|扫描件|文档整理|文档.{0,4}表格|截图.{0,4}识字",
                       "pdf document extraction"),
    "slides": Topic("制作演示文稿", r"pptx?|幻灯片|演示文稿|答辩展示|汇报演示|做.{0,5}课件|powerpoint|slide deck",
                    r"powerpoint|pptx|presentation slides|slide deck|幻灯片|演示文稿", "topic:pptx presentation"),
    "sheets": Topic("处理表格数据", r"excel|电子表格|工作簿|合并表格|数据透视|清洗数据|表格处理|数据清洗|xlsx",
                    r"excel|spreadsheet|xlsx|data cleaning|电子表格|表格处理", "spreadsheet data cleaning"),
    "notes": Topic("整理笔记和资料", r"笔记|知识库|资料归档|obsidian|知识管理|整理资料|收集资料",
                   r"note taking|knowledge base|obsidian|knowledge management|个人知识库|笔记", "topic:knowledge-management offline"),
    "charts": Topic("制作图表和可视化", r"科研绘图|科研图|可视化|画图表|作图|数据图表|统计图|仪表盘|流程图|架构图|思维导图",
                    r"visualization|visualisation|charting|dashboard|diagram|mind map|可视化|流程图", "topic:data-visualization"),
    "video": Topic("制作视频和动画", r"视频剪辑|剪视频|生成视频|制作视频|做视频|视频制作|视频字幕|动画|剪辑视频|分镜",
                   r"video editing|video editor|animation|subtitle|motion graphics|视频剪辑|动画制作", "video editing automation", GENERAL),
    "images": Topic("制作和编辑图片", r"图片处理|修图|抠图|图片编辑|生成图片|画图|海报设计|插画",
                    r"image editor|image processing|image manipulation|background removal|图片处理|图像编辑", "image editor offline", GENERAL),
    "voice": Topic("录音转文字和字幕", r"语音转文字|语音识别|听写|转录|录音整理|会议纪要|自动字幕|(?:录音|音频|视频).{0,9}(?:文字|转写|字幕)|(?:生成|提取|做)字幕|speech.to.text|transcri(?:be|ption)",
                   r"speech recognition|speech.to.text|audio transcription|meeting notes|语音识别|语音转写", "speech transcription offline", GENERAL),
    "files": Topic("清理和整理文件", r"磁盘空间|清理.{0,6}(?:空间|盘|文件)|文件去重|整理文件|批量重命名|文件整理|释放空间|清理磁盘",
                   r"disk usage|duplicate file|disk space|file organizer|batch rename|文件去重|磁盘空间", "duplicate files disk usage", GENERAL),
    "models": Topic("在本机运行模型", r"本地模型|ollama|模型部署|离线模型|本地部署|模型清理|显存不足",
                    r"local inference|ollama|local llm|offline inference|本地模型|本地推理", "local inference tools", ASSISTANTS),
    "translation": Topic("翻译和对照阅读", r"翻译|双语阅读|中英对照|外文阅读|英译中|中译英|译成(?:中文|英语|英文)|translate",
                         r"translation|translator|bilingual|翻译|双语", "translator offline"),
}

# A Latin abbreviation can sit immediately next to Chinese text (e.g. “提取PDF表格”).
REQUESTS = {key: re.compile(topic.requests, re.I | re.ASCII) for key, topic in TOPICS.items()}
PROJECTS = {key: re.compile(topic.projects, re.I | re.ASCII) for key, topic in TOPICS.items()}
