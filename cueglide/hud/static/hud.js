'use strict';
const hudText={ko:{'policy.voice':'관리자 정책에 따라 음성 입력이 비활성화되었습니다.','policy.ask':'관리자 정책에 따라 Ask 모드만 사용할 수 있습니다.','policy.disabled':'정책에 따라 비활성','approval.title':'실행 승인','approval.vision':'화면 인식 기반','detail.app':'앱','detail.target':'대상','detail.text':'입력 내용','detail.window':'창','detail.source':'인식 방식','detail.action':'작업'},en:{'policy.voice':'Voice input is disabled by administrator policy.','policy.ask':'Administrator policy requires Ask mode.','policy.disabled':'Disabled by policy','approval.title':'Action approval','approval.vision':'Screen recognition based','detail.app':'App','detail.target':'Target','detail.text':'Text','detail.window':'Window','detail.source':'Recognition','detail.action':'Action'},ja:{'policy.voice':'管理者ポリシーにより音声入力が無効です。','policy.ask':'管理者ポリシーによりAskモードのみ使用できます。','policy.disabled':'ポリシーにより無効','approval.title':'操作の承認','approval.vision':'画面認識に基づく操作','detail.app':'アプリ','detail.target':'対象','detail.text':'入力内容','detail.window':'ウィンドウ','detail.source':'認識方法','detail.action':'操作'},zh:{'policy.voice':'管理员策略已禁用语音输入。','policy.ask':'管理员策略要求使用Ask模式。','policy.disabled':'策略已禁用','approval.title':'操作批准','approval.vision':'基于屏幕识别','detail.app':'应用','detail.target':'目标','detail.text':'输入内容','detail.window':'窗口','detail.source':'识别方式','detail.action':'操作'}};
hudText.ko["settings.assistant"]="도우미";
hudText.en["settings.assistant"]="Assistant";
hudText.ja["settings.assistant"]="アシスタント";
hudText.zh["settings.assistant"]="助手";
hudText.ko["settings.name"]="이름";
hudText.en["settings.name"]="Name";
hudText.ja["settings.name"]="名前";
hudText.zh["settings.name"]="名称";
hudText.ko["settings.nameHint"]="1~16자로 입력하세요.";
hudText.en["settings.nameHint"]="Use 1–16 characters.";
hudText.ja["settings.nameHint"]="1〜16文字で入力してください。";
hudText.zh["settings.nameHint"]="请输入1–16个字符。";
hudText.ko["settings.language"]="언어";
hudText.en["settings.language"]="Language";
hudText.ja["settings.language"]="言語";
hudText.zh["settings.language"]="语言";
hudText.ko["settings.voiceEnabled"]="음성 사용";
hudText.en["settings.voiceEnabled"]="Enable voice";
hudText.ja["settings.voiceEnabled"]="音声を使用";
hudText.zh["settings.voiceEnabled"]="启用语音";
hudText.ko["settings.revoke"]="마이크 동의 해제";
hudText.en["settings.revoke"]="Revoke microphone consent";
hudText.ja["settings.revoke"]="マイクの同意を解除";
hudText.zh["settings.revoke"]="撤销麦克风授权";
hudText.ko["settings.execution"]="실행";
hudText.en["settings.execution"]="Execution";
hudText.ja["settings.execution"]="実行";
hudText.zh["settings.execution"]="执行";
hudText.ko["settings.defaultMode"]="기본 실행 모드";
hudText.en["settings.defaultMode"]="Default mode";
hudText.ja["settings.defaultMode"]="既定のモード";
hudText.zh["settings.defaultMode"]="默认模式";
hudText.ko["settings.council"]="멀티 도깨비 합의";
hudText.en["settings.council"]="Multi-assistant council";
hudText.ja["settings.council"]="複数アシスタントの合議";
hudText.zh["settings.council"]="多助手协商";
hudText.ko["settings.about"]="정보";
hudText.en["settings.about"]="About";
hudText.ja["settings.about"]="情報";
hudText.zh["settings.about"]="关于";
hudText.ko["settings.version"]="버전";
hudText.en["settings.version"]="Version";
hudText.ja["settings.version"]="バージョン";
hudText.zh["settings.version"]="版本";
hudText.ko["settings.policy"]="관리자 정책";
hudText.en["settings.policy"]="Administrator policy";
hudText.ja["settings.policy"]="管理者ポリシー";
hudText.zh["settings.policy"]="管理员策略";
hudText.ko["settings.audit"]="감사 로그";
hudText.en["settings.audit"]="Audit log";
hudText.ja["settings.audit"]="監査ログ";
hudText.zh["settings.audit"]="审计日志";
hudText.ko["settings.save"]="설정 저장";
hudText.en["settings.save"]="Save settings";
hudText.ja["settings.save"]="設定を保存";
hudText.zh["settings.save"]="保存设置";
hudText.ko["settings.saved"]="설정을 저장했습니다.";
hudText.en["settings.saved"]="Settings saved.";
hudText.ja["settings.saved"]="設定を保存しました。";
hudText.zh["settings.saved"]="设置已保存。";
hudText.ko["settings.unlocked"]="추가 잠금 없음";
hudText.en["settings.unlocked"]="No additional restrictions";
hudText.ja["settings.unlocked"]="追加の制限なし";
hudText.zh["settings.unlocked"]="无额外限制";
hudText.ko["depth.fast"]="빠름";
hudText.en["depth.fast"]="Fast";
hudText.ja["depth.fast"]="高速";
hudText.zh["depth.fast"]="快速";
hudText.ko["depth.balanced"]="균형";
hudText.en["depth.balanced"]="Balanced";
hudText.ja["depth.balanced"]="標準";
hudText.zh["depth.balanced"]="均衡";
hudText.ko["depth.deep"]="깊게";
hudText.en["depth.deep"]="Deep";
hudText.ja["depth.deep"]="深く";
hudText.zh["depth.deep"]="深入";
hudText.ko["depth.fastHelp"]="간단한 작업에 빠르게 답합니다.";
hudText.en["depth.fastHelp"]="Quick responses for simple tasks.";
hudText.ja["depth.fastHelp"]="簡単な作業に素早く回答します。";
hudText.zh["depth.fastHelp"]="快速处理简单任务。";
hudText.ko["depth.balancedHelp"]="속도와 검토 수준의 균형을 맞춥니다.";
hudText.en["depth.balancedHelp"]="Balance speed and careful review.";
hudText.ja["depth.balancedHelp"]="速度と検討のバランスを取ります。";
hudText.zh["depth.balancedHelp"]="平衡速度与审慎程度。";
hudText.ko["depth.deepHelp"]="복잡한 작업을 더 신중히 검토합니다.";
hudText.en["depth.deepHelp"]="More careful review for complex tasks.";
hudText.ja["depth.deepHelp"]="複雑な作業を慎重に検討します。";
hudText.zh["depth.deepHelp"]="更审慎地分析复杂任务。";
hudText.ko["approval.confirm"]="위험을 확인했으며 실행에 동의합니다.";
hudText.en["approval.confirm"]="I understand the risk and approve this action.";
hudText.ja["approval.confirm"]="リスクを確認し、この操作に同意します。";
hudText.zh["approval.confirm"]="我已了解风险并同意执行。";
hudText.ko["approval.keyboard"]="키보드: 확인란 선택 후 허용 버튼에서 Enter";
hudText.en["approval.keyboard"]="Keyboard: check the box, then press Enter on Allow.";
hudText.ja["approval.keyboard"]="キーボード：確認欄を選び、許可ボタンでEnter。";
hudText.zh["approval.keyboard"]="键盘：勾选确认框后，在允许按钮上按Enter。";
hudText.ko["composer.region"]="영역 선택";
hudText.en["composer.region"]="Select region";
hudText.ja["composer.region"]="領域を選択";
hudText.zh["composer.region"]="选择区域";
hudText.ko["region.selecting"]="영역을 드래그하세요 · Esc 취소";
hudText.en["region.selecting"]="Drag to select a region · Esc to cancel";
hudText.ja["region.selecting"]="領域をドラッグ · Escでキャンセル";
hudText.zh["region.selecting"]="拖动选择区域 · Esc取消";
hudText.ko["region.label"]="선택 영역";
hudText.en["region.label"]="Selected region";
hudText.ja["region.label"]="選択領域";
hudText.zh["region.label"]="所选区域";
hudText.ko["region.clear"]="선택 영역 해제";
hudText.en["region.clear"]="Clear selected region";
hudText.ja["region.clear"]="選択領域を解除";
hudText.zh["region.clear"]="清除所选区域";
hudText.ko["region.expired"]="선택이 만료되었습니다. 다시 선택해 주세요.";
hudText.en["region.expired"]="Selection expired. Select a region again.";
hudText.ja["region.expired"]="選択が期限切れです。再度選択してください。";
hudText.zh["region.expired"]="选择已过期，请重新选择。";
hudText.ko["region.small"]="작은 영역(40×40)으로 선택했습니다.";
hudText.en["region.small"]="Selected a small region (40×40).";
hudText.ja["region.small"]="小さな領域（40×40）を選択しました。";
hudText.zh["region.small"]="已选择小区域（40×40）。";
hudText.ko["region.cancelled"]="영역 선택을 취소했습니다.";
hudText.en["region.cancelled"]="Region selection cancelled.";
hudText.ja["region.cancelled"]="領域選択をキャンセルしました。";
hudText.zh["region.cancelled"]="已取消区域选择。";
hudText.ko["region.failed"]="영역을 선택하지 못했습니다. 다시 시도해 주세요.";
hudText.en["region.failed"]="Could not select a region. Try again.";
hudText.ja["region.failed"]="領域を選択できませんでした。再試行してください。";
hudText.zh["region.failed"]="无法选择区域，请重试。";
hudText.ko["region.unknownApp"]="앱 미확인";
hudText.en["region.unknownApp"]="Unknown app";
hudText.ja["region.unknownApp"]="アプリ不明";
hudText.zh["region.unknownApp"]="未知应用";
hudText.ko["region.preview"]="선택 영역 미리보기";
hudText.en["region.preview"]="Selected region preview";
hudText.ja["region.preview"]="選択領域のプレビュー";
hudText.zh["region.preview"]="所选区域预览";
hudText.ko["region.ask"]="이거 뭐야";
hudText.en["region.ask"]="What is this?";
hudText.ja["region.ask"]="これは何？";
hudText.zh["region.ask"]="这是什么？";
hudText.ko["region.click"]="여기 눌러";
hudText.en["region.click"]="Click here";
hudText.ja["region.click"]="ここをクリック";
hudText.zh["region.click"]="点击这里";
hudText.ko["region.summarize"]="이 부분 요약";
hudText.en["region.summarize"]="Summarize this region";
hudText.ja["region.summarize"]="この部分を要約";
hudText.zh["region.summarize"]="总结此区域";
hudText.ko["voice.modeTitle"]="음성 대화";
hudText.en["voice.modeTitle"]="Voice conversation";
hudText.ja["voice.modeTitle"]="音声会話";
hudText.zh["voice.modeTitle"]="语音对话";
hudText.ko["voice.modeHint"]="말씀해 주세요. 실시간으로 받아씁니다.";
hudText.en["voice.modeHint"]="Speak naturally. Your words appear here.";
hudText.ja["voice.modeHint"]="お話しください。ここに文字起こしします。";
hudText.zh["voice.modeHint"]="请讲话，实时转写将显示在这里。";
hudText.ko["voice.modeExit"]="Esc · HUD로 돌아가기";
hudText.en["voice.modeExit"]="Esc · Return to HUD";
hudText.ja["voice.modeExit"]="Esc · HUDに戻る";
hudText.zh["voice.modeExit"]="Esc · 返回HUD";
hudText.ko["voice.modeClose"]="음성 모드 닫기";
hudText.en["voice.modeClose"]="Close voice mode";
hudText.ja["voice.modeClose"]="音声モードを閉じる";
hudText.zh["voice.modeClose"]="关闭语音模式";
hudText.ko["voice.modeStart"]="말하기 시작";
hudText.en["voice.modeStart"]="Start speaking";
hudText.ja["voice.modeStart"]="話し始める";
hudText.zh["voice.modeStart"]="开始说话";
hudText.ko["voice.modeStop"]="듣기 중지";
hudText.en["voice.modeStop"]="Stop listening";
hudText.ja["voice.modeStop"]="聞き取りを停止";
hudText.zh["voice.modeStop"]="停止聆听";
hudText.ko["settings.subscriptions"]="구독 연결";
hudText.en["settings.subscriptions"]="Subscription connections";
hudText.ja["settings.subscriptions"]="サブスクリプション連携";
hudText.zh["settings.subscriptions"]="订阅连接";
hudText.ko["settings.claudeSubscription"]="Claude 구독 · Opus / Sonnet";
hudText.en["settings.claudeSubscription"]="Claude subscription · Opus / Sonnet";
hudText.ja["settings.claudeSubscription"]="Claudeサブスクリプション · Opus / Sonnet";
hudText.zh["settings.claudeSubscription"]="Claude订阅 · Opus / Sonnet";
hudText.ko["settings.codexSubscription"]="Codex 구독";
hudText.en["settings.codexSubscription"]="Codex subscription";
hudText.ja["settings.codexSubscription"]="Codexサブスクリプション";
hudText.zh["settings.codexSubscription"]="Codex订阅";
hudText.ko["settings.subscriptionConsent"]="이 PC에 로그인된 CLI 구독을 사용합니다. 화면 이미지는 전송하지 않으며 도구 실행은 도깨비 승인 규칙을 따릅니다. 연결에 동의하시겠습니까?";
hudText.en["settings.subscriptionConsent"]="Use the CLI subscription signed in on this PC. Screen images are not sent, and tools follow Dokkaebi approval rules. Do you consent to connect?";
hudText.ja["settings.subscriptionConsent"]="このPCでログイン済みのCLIサブスクリプションを使用します。画面画像は送信せず、ツール実行にはドッケビの承認ルールが適用されます。連携に同意しますか？";
hudText.zh["settings.subscriptionConsent"]="使用此电脑已登录的CLI订阅。不发送屏幕图像，工具执行遵循Dokkaebi批准规则。是否同意连接？";
hudText.ko["model.subscription"]="구독";
hudText.en["model.subscription"]="Subscription";
hudText.ja["model.subscription"]="サブスクリプション";
hudText.zh["model.subscription"]="订阅";
hudText.ko["budget.setting"]="작업 단계 한도";
hudText.en["budget.setting"]="Task step limit";
hudText.ja["budget.setting"]="作業ステップ上限";
hudText.zh["budget.setting"]="任务步骤上限";
hudText.ko["budget.help"]="한 번 요청에 도깨비가 실행할 수 있는 최대 단계 수입니다. 찾기·보기는 0.25, 클릭·입력·키는 1단계로 계산합니다.";
hudText.en["budget.help"]="Maximum steps per request. Find/view count as 0.25; click/type/keys count as 1 step.";
hudText.ja["budget.help"]="1回のリクエストの最大ステップ数です。検索・表示は0.25、クリック・入力・キーは1ステップです。";
hudText.zh["budget.help"]="每次请求的最大步骤数。查找、查看计0.25步；点击、输入、按键计1步。";
hudText.ko["budget.counter"]="단계";
hudText.en["budget.counter"]="Steps";
hudText.ja["budget.counter"]="ステップ";
hudText.zh["budget.counter"]="步骤";
hudText.ko["budget.admin"]="관리자 상한";
hudText.en["budget.admin"]="Administrator cap";
hudText.ja["budget.admin"]="管理者上限";
hudText.zh["budget.admin"]="管理员上限";
hudText.ko["budget.continue"]="계속";
hudText.en["budget.continue"]="Continue";
hudText.ja["budget.continue"]="続行";
hudText.zh["budget.continue"]="继续";
hudText.ko["approval.turn"]="이번 요청 나머지 허용";
hudText.en["approval.turn"]="Allow remaining actions in this request";
hudText.ja["approval.turn"]="このリクエストの残りを許可";
hudText.zh["approval.turn"]="允许本次请求的剩余操作";
hudText.ko["mode.basic"]="기본";
hudText.en["mode.basic"]="Standard";
hudText.ja["mode.basic"]="標準";
hudText.zh["mode.basic"]="默认";
hudText.ko["mode.cautious"]="신중";
hudText.en["mode.cautious"]="Cautious";
hudText.ja["mode.cautious"]="慎重";
hudText.zh["mode.cautious"]="谨慎";
hudText.ko["mode.basicHelp"]="허용된 작업은 실행하고, 미허용·보안 민감 작업만 확인합니다.";
hudText.en["mode.basicHelp"]="Run permitted actions; confirm unpermitted or sensitive actions.";
hudText.ja["mode.basicHelp"]="許可済みの操作を実行し、未許可・機密操作のみ確認します。";
hudText.zh["mode.basicHelp"]="执行已允许的操作，仅确认未授权或敏感操作。";
hudText.ko["mode.cautiousHelp"]="모든 실행 단계를 먼저 확인합니다.";
hudText.en["mode.cautiousHelp"]="Confirm every action step.";
hudText.ja["mode.cautiousHelp"]="すべての実行ステップを確認します。";
hudText.zh["mode.cautiousHelp"]="每个执行步骤均需确认。";
hudText.ko["approval.unpermitted"]="허용되지 않은 작업";
hudText.en["approval.unpermitted"]="Action not yet permitted";
hudText.ja["approval.unpermitted"]="未許可の操作";
hudText.zh["approval.unpermitted"]="尚未允许的操作";
hudText.ko["approval.sensitive"]="보안 확인 필요";
hudText.en["approval.sensitive"]="Security confirmation required";
hudText.ja["approval.sensitive"]="セキュリティ確認が必要";
hudText.zh["approval.sensitive"]="需要安全确认";
hudText.ko["approval.always"]="다음부터 묻지 않기";
hudText.en["approval.always"]="Remember this permission";
hudText.ja["approval.always"]="次回から確認しない";
hudText.zh["approval.always"]="下次不再询问";
hudText.ko["approval.noRemember"]="고위험 작업은 항상 확인합니다";
hudText.en["approval.noRemember"]="High-risk actions always require confirmation.";
hudText.ja["approval.noRemember"]="高リスクの操作は常に確認します。";
hudText.zh["approval.noRemember"]="高风险操作始终需要确认。";
hudText.ko["rules.title"]="승인 규칙";
hudText.en["rules.title"]="Approval rules";
hudText.ja["rules.title"]="承認ルール";
hudText.zh["rules.title"]="批准规则";
hudText.ko["rules.empty"]="저장된 승인 규칙이 없습니다.";
hudText.en["rules.empty"]="No remembered approval rules.";
hudText.ja["rules.empty"]="保存された承認ルールはありません。";
hudText.zh["rules.empty"]="没有已保存的批准规则。";
hudText.ko["rules.disabled"]="관리자 정책에 따라 승인 규칙을 저장할 수 없습니다.";
hudText.en["rules.disabled"]="Administrator policy disables remembered approvals.";
hudText.ja["rules.disabled"]="管理者ポリシーにより承認ルールを保存できません。";
hudText.zh["rules.disabled"]="管理员策略禁止记住批准规则。";
hudText.ko["rules.delete"]="삭제";
hudText.en["rules.delete"]="Delete";
hudText.ja["rules.delete"]="削除";
hudText.zh["rules.delete"]="删除";
hudText.ko["rules.used"]="사용";
hudText.en["rules.used"]="Used";
hudText.ja["rules.used"]="使用";
hudText.zh["rules.used"]="使用";
hudText.ko["rules.last"]="마지막";
hudText.en["rules.last"]="Last used";
hudText.ja["rules.last"]="最終使用";
hudText.zh["rules.last"]="最后使用";
hudText.ko["rules.auto"]="규칙 자동 승인";
hudText.en["rules.auto"]="Approved by rule";
hudText.ja["rules.auto"]="ルールで自動承認";
hudText.zh["rules.auto"]="规则自动批准";
for(const [lang,current,view] of [['ko','현재','보기'],['en','Current','View'],['ja','現在','表示'],['zh','当前','查看']]){hudText[lang]['session.current']=current;hudText[lang]['session.view']=view;}
hudText.ko["session.search"]="제목 검색";
hudText.en["session.search"]="Search titles";
hudText.ja["session.search"]="タイトル検索";
hudText.zh["session.search"]="搜索标题";
hudText.ko["session.starred"]="즐겨찾는 세션";
hudText.en["session.starred"]="Starred sessions";
hudText.ja["session.starred"]="お気に入りセッション";
hudText.zh["session.starred"]="收藏会话";
hudText.ko["session.star"]="즐겨찾기";
hudText.en["session.star"]="Star";
hudText.ja["session.star"]="お気に入り";
hudText.zh["session.star"]="收藏";
hudText.ko["session.unstar"]="즐겨찾기 해제";
hudText.en["session.unstar"]="Unstar";
hudText.ja["session.unstar"]="お気に入り解除";
hudText.zh["session.unstar"]="取消收藏";
hudText.ko["session.execution.idle"]="대기";
hudText.en["session.execution.idle"]="Idle";
hudText.ja["session.execution.idle"]="待機";
hudText.zh["session.execution.idle"]="空闲";
hudText.ko["session.execution.running"]="실행 중";
hudText.en["session.execution.running"]="Running";
hudText.ja["session.execution.running"]="実行中";
hudText.zh["session.execution.running"]="运行中";
hudText.ko["session.execution.interrupted"]="중단됨";
hudText.en["session.execution.interrupted"]="Interrupted";
hudText.ja["session.execution.interrupted"]="中断";
hudText.zh["session.execution.interrupted"]="已中断";
hudText.ko["session.execution.error"]="오류";
hudText.en["session.execution.error"]="Error";
hudText.ja["session.execution.error"]="エラー";
hudText.zh["session.execution.error"]="错误";
hudText.ko["session.needsReask"]="이전 승인은 중단됐습니다. 화면을 다시 확인하고 새 요청을 보내세요.";
hudText.en["session.needsReask"]="Previous approval was interrupted. Check the screen and send a new request.";
hudText.ja["session.needsReask"]="以前の承認は中断されました。画面を確認し、新しい依頼を送信してください。";
hudText.zh["session.needsReask"]="之前的批准已中断。请检查屏幕并发送新请求。";
hudText.ko["session.pending"]="승인 복원 정보를 확인 중입니다";
hudText.en["session.pending"]="Checking pending approval";
hudText.ja["session.pending"]="承認の復元情報を確認中";
hudText.zh["session.pending"]="正在检查待批准信息";
hudText.ko["prompts.title"]="즐겨찾는 명령";
hudText.en["prompts.title"]="Saved prompts";
hudText.ja["prompts.title"]="保存した指示";
hudText.zh["prompts.title"]="收藏指令";
hudText.ko["prompts.add"]="현재 입력 저장";
hudText.en["prompts.add"]="Save current input";
hudText.ja["prompts.add"]="現在の入力を保存";
hudText.zh["prompts.add"]="保存当前输入";
hudText.ko["prompts.insert"]="입력란에 넣기";
hudText.en["prompts.insert"]="Insert into composer";
hudText.ja["prompts.insert"]="入力欄に挿入";
hudText.zh["prompts.insert"]="插入输入框";
hudText.ko["prompts.delete"]="삭제";
hudText.en["prompts.delete"]="Delete";
hudText.ja["prompts.delete"]="削除";
hudText.zh["prompts.delete"]="删除";
hudText.ko["prompts.empty"]="저장한 명령이 없습니다";
hudText.en["prompts.empty"]="No saved prompts";
hudText.ja["prompts.empty"]="保存された指示はありません";
hudText.zh["prompts.empty"]="暂无收藏指令";
hudText.ko["prompts.text"]="저장할 명령 (최대 500자)";
hudText.en["prompts.text"]="Prompt to save (up to 500 characters)";
hudText.ja["prompts.text"]="保存する指示（500文字まで）";
hudText.zh["prompts.text"]="要收藏的指令（最多500字符）";
hudText.ko["model.fallback"]="허용된 모델 {from} → {to}로 전환했습니다";
hudText.en["model.fallback"]="Switched between enabled models: {from} → {to}";
hudText.ja["model.fallback"]="許可されたモデルを切り替えました: {from} → {to}";
hudText.zh["model.fallback"]="已切换允许的模型: {from} → {to}";
hudText.ko["context.estimated"]="추정 사용량";
hudText.en["context.estimated"]="Estimated usage";
hudText.ja["context.estimated"]="推定使用量";
hudText.zh["context.estimated"]="估计用量";
hudText.ko["approval.sensitiveKeyboard"]="Enter로 허용할 수 없습니다. 확인 후 허용 버튼에서 Space 또는 클릭하세요.";
hudText.en["approval.sensitiveKeyboard"]="Enter cannot approve. Confirm, then press Space on Allow or click it.";
hudText.ja["approval.sensitiveKeyboard"]="Enterでは承認できません。確認後、許可ボタンでSpaceまたはクリックしてください。";
hudText.zh["approval.sensitiveKeyboard"]="Enter不能批准。确认后，在允许按钮上按空格或单击。";
for(const [lang,value]of [['ko','허용 · Space / 클릭'],['en','Allow · Space / click'],['ja','許可 · Space / クリック'],['zh','允许 · 空格 / 单击']])hudText[lang]['approval.explicitAllow']=value;
for(const [lang,ok,changed,final,drift]of [['ko','검증 완료','변경 감지: {labels}','최종 검증','변경 감지: {labels}'],['en','Verified','Changes detected: {labels}','Final verification','Drift detected: {labels}'],['ja','検証済み','変更検出: {labels}','最終検証','変更検出: {labels}'],['zh','已验证','检测到变化: {labels}','最终验证','检测到变化: {labels}']])Object.assign(hudText[lang],{'verify.ok':ok,'verify.changed':changed,'verify.final':final,'verify.drift':drift});
const t=(key,vars={})=>{const value=window.DokkaebiI18n?.t(key,vars);return value&&value!==key?value:(hudText[window.DokkaebiI18n?.lang||'ko']?.[key]||key).replace(/\{(\w+)\}/g,(m,k)=>vars[k]??m)};
const $=id=>document.getElementById(id), params=new URLSearchParams(location.search), demo=params.get('demo')==='1';
if(params.has('lang'))window.DokkaebiI18n.setLang(params.get('lang'));
const uiPolicy={voice:demo,force_ask:false,allow_auto:true};
const userSettings={vision_model:'auto',assistantName:'도깨비',lang:window.DokkaebiI18n.lang,autoVoiceSend:true,voice:true,defaultMode:'auto',council:false,depth:'balanced',subscriptions:{claude:false,codex:false},tourDone:false,tourVersion:0,maxSteps:null,miniMode:'full',miniTopmost:true};
let selectedRegion=null,regionVersion=0,regionRequest=false,regionTimer=null,stateRevision=0;
let voiceModeActive=false,voicePlaceholder=null,voiceReturnFocus=null,voiceUtterance=null,voiceGeneration=0;
let tourBootstrapStarted=false,tourPersisted=false,tourSaveInFlight=null;
let windowMode='full',miniChosen=false,windowReady=true,windowRequest=0,miniAlerts=new Map();
let accountSnapshot={strategy:'stay',switch_threshold:0.9,accounts:[]};
let endpointItems=[],endpointEditing=null;
let promptItems=[],searchSequence=0,searchTimer=null,approvalResolving=false;const notificationItems=new Map();
let sessionState={active_id:null,sessions:[]},sessionLoadVersion=0,contextHealth={percent:0,state:'ok'};
let currentSuggestions={allowed:true,suggestions:[]};
let currentRules={allowed:true,rules:[]};
let currentBudget={used:0,limit:null,admin_cap:null,stopped:false};
const modelLabels=new Map();let selectedModelId=null;
let state='idle',mode='ask',approval=null,recognition=null,space=false,cancelled=false,demoTimers=[];
const verificationRecords=new Map();const toolDisplay=new Map();let failedFindTurn=null;const activityRows=new Map();const messages=new Map(),toolChips=new Map(),labels={idle:t('status.idle'),listening:t('status.listening'),thinking:t('status.thinking'),acting:t('status.acting'),waiting:t('status.waiting')};
const url=path=>path+(path.includes('?')?'&':'?')+'t='+encodeURIComponent(params.get('t')||'');
const notice=text=>$('notice').textContent=text;
async function api(path,data,options={}){if(demo)return {ok:true};const start=performance.now();try{const r=await fetch(url(path),{method:data===undefined?'GET':'POST',headers:{'Content-Type':'application/json'},body:data===undefined?undefined:JSON.stringify(data),...options});if(!r.ok)throw Error();if(r.status===204)return {ok:true};return await r.json()}catch(e){notice(t('error.request'));throw e}}
function add(role,text,turn){let a=document.createElement('article');a.className=role;const l=document.createElement('label');l.textContent=role==='user'?t('chat.you'):userSettings.assistantName;if(role!=='user')l.dataset.assistantSpeaker='true';const p=document.createElement('p');p.textContent=text;a.append(l,p);$('history').append(a);if(role==='assistant'&&text)$('miniLatest').textContent=text;if(turn!==undefined)messages.set(role+turn,p);$('history').scrollTop=$('history').scrollHeight;return a}
function suggestions(active){$('suggestions').replaceChildren();const keys=selectedRegion&&!selectedRegion.expired?['region.ask','region.click','region.summarize']:active?['suggest.address','suggest.click','suggest.windows']:['suggest.chrome','suggest.notepad','suggest.windows'];for(const key of keys){const button=document.createElement('button');button.type='button';button.textContent=t(key);button.onclick=()=>{$('input').value=t(key);$('input').focus()};$('suggestions').append(button)}}
let latestContext={};
function context(c={}){latestContext=c;if(Object.prototype.hasOwnProperty.call(c,'region'))updateRegion(c.region);$('context').replaceChildren();[[t('context.window'),c.window?.title||t('context.noWindow')],[t('context.target'),c.target?.name||t('context.noTarget')],[t('context.action'),c.last_action||t('context.noAction')]].forEach(([k,v])=>{const row=document.createElement('div');row.className='ctx';const s=document.createElement('span');s.textContent=k;const b=document.createElement('button');b.textContent=v;b.title=t('context.clear');b.onclick=()=>{if(confirm(t('context.confirm')))reset()};row.append(s,b);$('context').append(row)});renderRegion();suggestions(!!c.window)}
function event(type,d){if(type==='verify'){renderVerification(d);return}if(type==='accounts'){renderAccounts(d);return}if(type==='window'){applyWindowState(d);return}if(type==='approval'||(type==='tool'&&d.tier==='sensitive'))expandMini('approval');if(type==='error'){miniAlerts.set('error',d.text||t(d.key||'error.request',d.vars||{}));expandMini('error');}if(type==='session'&&d.change==='handoff'){miniAlerts.set('handoff',t('session.handoff'));expandMini('handoff');}if(type==='fallback'){showFallback(d);return}if(type==='approval'&&d.session_id&&sessionState.active_id&&d.session_id!==sessionState.active_id)return;if(type==='session'){handleSessionEvent(d);return}if(type==='context'&&('used_tokens' in d||'percent' in d)){if(!d.session_id||!sessionState.active_id||d.session_id===sessionState.active_id)renderContextHealth(d);return}if(type==='rules'){renderRules(d);if(d.suggestions)renderSuggestions(d.suggestions);else loadSuggestions();return}if(type==='approval'&&d.tier==='sensitive')d={...d,risk:'high'};if(d.budget)renderBudget(d.budget);if(d.reason==='limit'||d.reason==='stop_limit'||d.key==='server.agent.limit_reached'||d.key==='server.agent.stop_limit')if(currentBudget.limit!==null)showContinue();if(['status','context','mode','approval','approval_end'].includes(type))stateRevision++;if(type==='region'){handleRegion(d);return}if(d.key){d={...d};if(type==='tool'||type==='approval')d.label=t(d.key,d.vars||{});else if(type==='error'||type==='message')d.text=t(d.key,d.vars||{})}if(d.detail_key&&type!=='approval'&&!d.detail)d={...d,detail:t(d.detail_key,d.detail_vars||d.detail_values||{})};if(type==='tool'){rememberTool(d);if(d.name==='find'&&d.phase==='failed'){failedFindTurn=d.turn;showCandidates(d)}}if(type==='message'&&failedFindTurn!==null&&d.turn===failedFindTurn)showCandidates(d);if(type==='tool'&&window.hudCharts){$('toolTimeline').style.display='block';window.hudCharts.timeline.add({...d,t:Date.now()})}if(type==='metrics'){renderMetrics(d);return}if(type==='status'){state=d.status;if(state==='selecting')expandMini('region');if(state==='idle')collapseMiniIfSafe();if(voiceModeActive)renderVoiceStatus(state);if(window.hudCharts)window.hudCharts.wave.setState(state);$('status').textContent=state==='selecting'?t('region.selecting'):userSettings.assistantName+' · '+({idle:'STANDBY',listening:'LISTENING',thinking:'THINKING',acting:'EXECUTING',waiting:'AWAITING APPROVAL'}[state]||'STANDBY');$('regionHint').hidden=state!=='selecting';$('regionHint').textContent=t('region.selecting');$('selectRegion').disabled=state!=='idle'||!!approval;$('sendButton').textContent=state==='idle'?'↑':'■';if($('continueTask'))$('continueTask').disabled=state!=='idle'||!!approval;$('sendButton').setAttribute('aria-label',t(state==='idle'?'input.send':'input.stop'));$('status').title=t('status.'+state);if(window.DokkaebiCore&&window.hudCoreMounted)setCoreState(state==='selecting'?'listening':state)}else if(type==='user')add('user',d.text,d.turn);else if(type==='delta'||type==='message'){let p=messages.get('assistant'+d.turn);if(!p){add('assistant','',d.turn);p=messages.get('assistant'+d.turn)}p.dataset.raw=type==='delta'?(p.dataset.raw||'')+d.text:d.text;renderMarkdown(p,p.dataset.raw);$('miniLatest').textContent=p.dataset.raw; if(voiceModeActive&&type==='message')speakVoice(d.text);$('history').scrollTop=$('history').scrollHeight}else if(type==='context')context(d);else if(type==='mode'){mode=d.mode;$('headerMode').textContent=t(mode==='ask'?'mode.cautious':'mode.basic');notice(t(mode==='ask'?'mode.cautiousHelp':'mode.basicHelp'));document.querySelectorAll('[data-mode]').forEach(b=>{b.textContent=t(b.dataset.mode==='ask'?'mode.cautious':'mode.basic');b.title=t(b.dataset.mode==='ask'?'mode.cautiousHelp':'mode.basicHelp');b.classList.toggle('selected',b.dataset.mode===mode);b.setAttribute('aria-pressed',String(b.dataset.mode===mode))})}else if(type==='error')notice(d.text);else if(type==='approval'){if(voiceModeActive)exitVoiceMode();approval={...d,expires:Date.now()+approvalRemaining(d)*1000};event('tool',{id:'approval-'+d.id,turn:d.turn,label:d.label,phase:'start',detail:t('approval.waiting')});const box=$('approval');box.replaceChildren();box.hidden=false;setCoreState('waiting');box.className=d.risk==='high'?'high':'';const title=document.createElement('strong');title.textContent=d.label;const p=approvalDetails(d);const reason=document.createElement('p');reason.className='approval-reason';reason.textContent=d.risk==='high'?t('approval.sensitive')+(d.reason?': '+approvalReason(d.reason):''):t('approval.unpermitted');p.prepend(reason);const allow=document.createElement('button');allow.id='approvalAllow';allow.className='primary';allow.textContent=t(d.risk==='high'?'approval.explicitAllow':'approval.allow');allow.onclick=e=>{if(d.risk!=='high'||e.detail>0||$('riskConfirm')?.checked)decide(true)};const deny=document.createElement('button');deny.id='approvalDeny';deny.textContent=t('approval.deny');deny.onclick=()=>decide(false);const actions=document.createElement('div');actions.className='approval-actions';const timer=document.createElement('span');timer.id='approvalTimer';timer.textContent=t('approval.remaining',{seconds:Math.ceil(approvalRemaining(d))});actions.append(timer,deny);if(['low','medium'].includes(d.risk)){const scopeButton=document.createElement('button');scopeButton.type='button';scopeButton.id='approvalTurn';scopeButton.textContent=t('approval.turn');scopeButton.onclick=()=>decide(true,'turn');actions.append(scopeButton)}actions.append(allow);if(d.risk!=='high'&&d.tier!=='sensitive'&&typeof d.remember_summary==='string'&&uiPolicy.allow_remembered_approvals!==false){const remember=document.createElement('div');remember.className='remember-approval';const summary=document.createElement('p');summary.textContent=d.remember_summary;const rememberButton=document.createElement('button');rememberButton.type='button';rememberButton.id='approvalAlways';rememberButton.textContent=t('approval.always');rememberButton.onclick=()=>decide(true,'always');remember.append(summary,rememberButton);if(d.tier==='unpermitted'&&!uiPolicy.force_ask&&Number.isInteger(d.approved_count)&&d.approved_count>=2){const hint=document.createElement('p');hint.className='frequent-approval-hint';hint.textContent=t('approval.frequentHint',{n:d.approved_count+1});remember.prepend(hint)}p.append(remember)}box.append(title,p,actions);box.tabIndex=-1;box.setAttribute('aria-label',d.label||t('approval.title'));box.focus();updateMiniApproval();if(d.risk==='high'){const warning=document.createElement('p');warning.textContent=t('approval.sensitiveKeyboard');const check=document.createElement('label');check.className='risk-confirm';const checkbox=document.createElement('input');checkbox.type='checkbox';checkbox.id='riskConfirm';check.append(checkbox,document.createTextNode(t('approval.confirm')));const alwaysCheck=document.createElement('p');alwaysCheck.textContent=t('approval.noRemember');box.append(check,warning,alwaysCheck)}}else if(type==='approval_end'){if(approval?.id===d.id){event('tool',{id:'approval-'+d.id,label:approval.label,phase:d.allowed?'done':'denied',detail:d.allowed?t('approval.approved'):t('approval.ended')});approval=null;$('approval').hidden=true;setCoreState(state);$('input').focus();collapseMiniIfSafe()}}else if(type==='tool'){if(!$('activity').querySelector('.event'))$('activity').replaceChildren();let row=activityRows.get(d.id);if(!row){row=document.createElement('div');row.className='event';activityRows.set(d.id,row);$('activity').prepend(row)}row.textContent=({start:'◌',done:'✓',failed:'!',denied:'×'}[d.phase]||'·')+' '+d.label;const detail=document.createElement('small');detail.textContent=window.DokkaebiI18n.formatTime(new Date(),{hour12:false,hour:'2-digit',minute:'2-digit',second:'2-digit'})+' · '+(d.detail||'');detail.textContent=window.DokkaebiI18n.formatTime(new Date(),{hour12:false,hour:'2-digit',minute:'2-digit',second:'2-digit'})+' · '+capTool(d.detail||'',240);row.append(detail);appendToolMeta(row,d);let chip=toolChips.get(d.id);if(!chip){chip=document.createElement('span');chip.className='chip';const parent=messages.get('assistant'+d.turn)?.parentElement||$('history').lastElementChild||$('history');parent.append(chip);toolChips.set(d.id,chip)}$('history').scrollTop=$('history').scrollHeight;chip.textContent=d.label+' · '+({start:t('phase.start'),done:t('tour.done'),failed:t('phase.failed'),denied:t('phase.denied')}[d.phase]||d.phase)}}
async function decide(allow,scope){if(!approval||approvalResolving||approval.expires<=Date.now()||(allow&&miniChosen&&(!windowReady||windowMode!=='mini_expanded')))return;const id=approval.id;approvalResolving=true;try{const r=await api('/api/approve',{id,allow,...(['turn','always'].includes(scope)?{scope}:{})});if(r.ok&&demo){event('approval_end',{id,allowed:allow});if(allow)finishDemo();else{demoTimers.forEach(clearTimeout);demoTimers=[];event('status',{status:'idle'})}}else if(!r.ok)notice(t('approval.expired'))}catch{}finally{approvalResolving=false}}
async function cancel(){cancelled=true;stopVoiceOutput();stopMeter();recognition?.abort();demoTimers.forEach(clearTimeout);demoTimers=[];try{await api('/api/cancel',{});if(demo){approval=null;$('approval').hidden=true;setCoreState(state);event('status',{status:'idle'})}notice(t('chat.cancelled'))}catch{}}
async function reset(){try{await api('/api/cancel',{});for(let attempt=0;;attempt++){try{await api('/api/reset',{});break}catch(e){if(attempt>=4)throw e;await new Promise(r=>setTimeout(r,250))}}demoTimers.forEach(clearTimeout);updateRegion(null);approval=null;$('approval').hidden=true;setCoreState(state);messages.clear();toolChips.clear();activityRows.clear();toolDisplay.clear();verificationRecords.clear();failedFindTurn=null;$('continueSuggestions')?.remove();renderBudget({used:0,stopped:false});$('candidateSuggestions')?.remove();$('history').replaceChildren();$('activity').replaceChildren();context();event('status',{status:'idle'});notice(t('chat.new'))}catch{}}
async function send(source){const text=$('input').value.trim();if(!text)return;if(state!=='idle'||approval){notice(t('chat.busy'));return}try{const submitted=await api('/api/chat',{text,lang:window.DokkaebiI18n.lang,depth:userSettings.depth,source:source==='voice'?'voice':'text'});if(source==='voice'&&submitted?.ok===true)voiceObservation('auto_send',text.length);$('input').value='';if(demo)runDemo(text)}catch{}}
$('composer').onsubmit=e=>{e.preventDefault();if(state!=='idle'||approval)cancel();else send()};$('input').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing&&e.keyCode!==229){e.preventDefault();e.stopPropagation();if(approval){if(approvalEnterAction(e.target,$('input').value,approval.risk,e.repeat)==='allow')decide(true)}else send()}};
document.addEventListener('keydown',e=>{if(e.isComposing||e.keyCode===229)return;if(e.key==='Escape'){e.preventDefault();if(voiceModeActive){exitVoiceMode();cancel();return}if($('sessionsDrawer').open){$('sessionsDrawer').close();return}if($('prefs').open){$('prefs').close();return}const menu=document.querySelector('details[open]');if(menu){menu.open=false;menu.querySelector('summary').focus();return}cancel()}if(e.key==='Enter'&&approval){const action=approvalEnterAction(e.target,$('input').value,approval.risk,e.repeat);if(action!=='native')e.preventDefault();if(action==='allow')decide(true)}if(e.code==='Space'&&!/INPUT|TEXTAREA|BUTTON/.test(e.target.tagName)&&!e.target.isContentEditable&&!e.repeat){e.preventDefault();space=true;startVoice()}});document.addEventListener('keyup',e=>{if(e.code==='Space'&&space){space=false;recognition?.stop()}});window.addEventListener('blur',()=>{if(space){space=false;recognition?.stop()}});
$('stop').onclick=cancel;$('reset').onclick=reset;$('mode').onclick=async e=>{const next=e.target.dataset.mode;if(!next||e.target.disabled||(next==='auto'&&(uiPolicy.force_ask||!uiPolicy.allow_auto)))return;try{await api('/api/mode',{mode:next});event('mode',{mode:next})}catch{}};$('settings').onclick=()=>{refreshSettingsPanel();loadVisionModels();loadRules();loadSuggestions();loadEndpoints();loadAccounts();$('prefs').showModal()};$('closePrefs').onclick=()=>$('prefs').close();
function stored(k){try{return localStorage.getItem(k)}catch{return null}}function save(k,v){try{localStorage.setItem(k,v)}catch{}}$('autoVoice').checked=stored('dokkaebi.autoVoice')!=='false';$('autoVoice').onchange=()=>{};
const Speech=window.SpeechRecognition||window.webkitSpeechRecognition;
function startVoice(){if(!uiPolicy.voice||!userSettings.voice||!Speech||state!=='idle')return;if(stored('dokkaebi.voiceConsent')!=='yes'){if(!confirm(t('voice.consent')))return;save('dokkaebi.voiceConsent','yes')}stopVoiceOutput();cancelled=false;recognition=new Speech();recognition.lang=window.DokkaebiI18n.speechLanguage();recognition.interimResults=true;recognition.onstart=()=>{enterVoiceMode();event('status',{status:'listening'});startMeter()};recognition.onresult=e=>{if(cancelled)return;return handleDictationResult(e)};recognition.onerror=()=>notice(t('voice.error'));recognition.onend=()=>{stopMeter();if(state==='listening')event('status',{status:'idle'})};try{recognition.start()}catch{notice(t('voice.failed'))}}
$('mic').onclick=$('orb').onclick=()=>{if(state==='listening')recognition?.stop();else startVoice()};if(!Speech){for(const id of ['mic','orb']){$(id).disabled=true;$(id).title=t('voice.unsupported')}$('voice').textContent=t('voice.textOnly')}
setInterval(()=>{if(approval&&$('approvalTimer'))$('approvalTimer').textContent=t('approval.remaining',{seconds:Math.max(0,Math.ceil((approval.expires-Date.now())/1000))});const now=new Date();$('clock').textContent=window.DokkaebiI18n.formatTime(now);$('date').textContent=window.DokkaebiI18n.formatDate(now)},1000);
function finishDemo(){event('status',{status:'acting'});event('tool',{id:'open',label:t('demo.open'),phase:'done',detail:t('demo.verified')});event('context',{window:{title:t('demo.tab'),app:'chrome'},target:null,last_action:t('demo.open')});event('message',{turn:'demo',text:t('demo.done')});event('status',{status:'idle'})}
function runDemo(text=t('suggest.chrome')){event('user',{turn:'demo',text});event('status',{status:'thinking'});event('message',{turn:'demo',text:t('demo.ready')});event('approval',{id:'demo-approval',label:t('demo.approval'),detail:t('demo.detail'),risk:'low'});event('status',{status:'waiting'});demoTimers.push(setTimeout(()=>{if(approval?.id==='demo-approval'){event('approval_end',{id:'demo-approval',allowed:true});finishDemo()}},7000))}
context();if(demo){$('connection').textContent=t('demo.connection');$('model').textContent=t('demo.preview');notice(t('demo.notice'));runDemo()}else{api('/api/state').then(s=>{applyPolicy(s.policy||{});renderBudget({limit:Object.prototype.hasOwnProperty.call(s,'effective_max_steps')?s.effective_max_steps:userSettings.maxSteps,admin_cap:s.admin_cap??null});restoreStateSnapshot(s);event('mode',s);event('status',s);context(s.context);$('model').textContent=typeof s.model==='string'?s.model:s.model?t('model.connected'):t('model.unset');if(s.lang&&!params.has('lang'))window.DokkaebiI18n.setLang(s.lang);syncModel(s.model);(s.history||[]).forEach(h=>add(h.role,h.text||h.content||'',h.turn))}).catch(()=>{});setTimeout(connectEvents,0)}


function renderMarkdown(target,text){target.replaceChildren();for(const line of String(text).split("\n")){const row=document.createElement("span");row.style.display="block";let value=line.replace(/^\s*[-*]\s+/,"• ");const re=/(`[^`]+`|\*\*[^*]+\*\*|\*[^*]+\*)/g;let at=0;for(const m of value.matchAll(re)){row.append(document.createTextNode(value.slice(at,m.index)));const token=m[0],tag=token.startsWith("`")?"code":token.startsWith("**")?"strong":"em",el=document.createElement(tag),n=tag==="strong"?2:1;el.textContent=token.slice(n,-n);row.append(el);at=m.index+token.length}row.append(document.createTextNode(value.slice(at)||(!value?"\u00a0":"")));target.append(row)}}
// Telemetry values are observations; missing samples remain gaps, never invented live.
const metricHistory={cpu:[],latency:[]};
function mountViz(){if(!window.DokkaebiViz||window.hudCharts)return;const v=window.DokkaebiViz;window.hudCharts={cpu:v.sparkline($('cpuGraph'),{max:100,unit:'%',color:'#69b4cc'}),latency:v.sparkline($('latencyGraph'),{unit:'ms',color:'#658bbd'}),gauge:v.gauge($('cpuGauge'),{max:100,unit:'%',label:'CPU'}),ram:v.bar($('ramBar')),wave:v.waveform($('voiceWave')),timeline:v.timeline($('toolTimeline'))};window.hudCharts.cpu.set(metricHistory.cpu);window.hudCharts.latency.set(metricHistory.latency);window.hudCharts.wave.setState(state)}mountViz();setTimeout(mountViz,1000);
function renderMetrics(m){const valid=x=>typeof x==='number'&&Number.isFinite(x);if(valid(m.cpu)){$('cpuGauge').style.visibility='visible';metricHistory.cpu.push(m.cpu);metricHistory.cpu=metricHistory.cpu.slice(-60);$('cpuValue').replaceChildren(document.createTextNode(m.cpu.toFixed(1)));const unit=document.createElement('em');unit.textContent='%';$('cpuValue').append(unit)}if(valid(m.model_latency_ms)){metricHistory.latency.push(m.model_latency_ms);metricHistory.latency=metricHistory.latency.slice(-60);$('latency').textContent=Math.round(m.model_latency_ms)+' ms'}if(window.hudCharts){window.hudCharts.cpu.set(metricHistory.cpu);window.hudCharts.latency.set(metricHistory.latency);if(valid(m.cpu))window.hudCharts.gauge.set(m.cpu);if(valid(m.ram_used_gb)&&valid(m.ram_total_gb))window.hudCharts.ram.set(m.ram_used_gb,m.ram_total_gb)}if(valid(m.ram_used_gb)&&valid(m.ram_total_gb)&&m.ram_total_gb>0){$('ramValue').textContent=m.ram_used_gb.toFixed(1)+' / '+m.ram_total_gb.toFixed(1)+' GB';$('ramFill').style.width=Math.min(100,m.ram_used_gb/m.ram_total_gb*100)+'%'}if(valid(m.uptime_s)){const n=Math.floor(m.uptime_s);$('uptime').textContent=[Math.floor(n/3600),Math.floor(n/60)%60,n%60].map(v=>String(v).padStart(2,'0')).join(':')}if(m.model)syncModel(m.model);if(m.voice!==undefined&&uiPolicy.voice)$('voice').textContent=typeof m.voice==='boolean'?(m.voice?t('voice.available'):t('voice.unavailable')):String(m.voice);$('signal').classList.toggle('live',!!m.connected);$('signal').title=m.connected?t('connection.connected'):t('connection.checking');$('signal').setAttribute('aria-label',$('signal').title)}
if(demo){let tick=0;const sample=()=>{tick++;renderMetrics({cpu:18+Math.sin(tick*.4)*9+Math.sin(tick*1.7)*3,ram_used_gb:12.4+Math.sin(tick*.1)*.1,ram_total_gb:32,model_latency_ms:280+Math.sin(tick*.3)*75,uptime_s:3420+tick,model:'DOKKAEBI · DEMO',voice:t('demo.voice'),connected:true})};for(let i=0;i<60;i++)sample();setInterval(sample,1000)}else{fetch(url('/api/metrics?history=1')).then(r=>r.ok?r.json():null).then(data=>{if(!data)return;const history=Array.isArray(data)?data:data.history;if(Array.isArray(history))history.slice(-60).forEach(renderMetrics);if(!Array.isArray(data))renderMetrics(data.current||data)}).catch(()=>{})}
function mountCore(){if(!window.DokkaebiCore||window.hudCoreMounted)return;try{const result=window.DokkaebiCore.mount($('orb'));if(result===false)return;window.hudCoreMounted=true;setCoreState(state);window.DokkaebiCore.setLevel(0)}catch{notice(t('core.error'))}}
mountCore();setTimeout(mountCore,1000);

(function(){const now=new Date();$('clock').textContent=window.DokkaebiI18n.formatTime(now);$('date').textContent=window.DokkaebiI18n.formatDate(now)})();

let meterStream=null,meterContext=null,meterFrame=0,meterGeneration=0;
async function startMeter(){const generation=++meterGeneration;try{if(!uiPolicy.voice||!userSettings.voice||stored('dokkaebi.voiceConsent')!=='yes'||!navigator.mediaDevices?.getUserMedia)return;const stream=await navigator.mediaDevices.getUserMedia({audio:true});if(generation!==meterGeneration||state!=='listening'){stream.getTracks().forEach(t=>t.stop());return}meterStream=stream;meterContext=new (window.AudioContext||window.webkitAudioContext)();const analyser=meterContext.createAnalyser();analyser.fftSize=256;meterContext.createMediaStreamSource(stream).connect(analyser);const samples=new Float32Array(analyser.fftSize);function sample(){if(generation!==meterGeneration)return;analyser.getFloatTimeDomainData(samples);let sum=0;for(const n of samples)sum+=n*n;const level=Math.min(1,Math.sqrt(sum/samples.length)*5);window.DokkaebiCore?.setLevel(level);window.hudCharts?.wave.level(level);meterFrame=requestAnimationFrame(sample)}sample()}catch{stopMeter()}}
function stopMeter(){meterGeneration++;cancelAnimationFrame(meterFrame);meterStream?.getTracks().forEach(t=>t.stop());meterStream=null;meterContext?.close().catch(()=>{});meterContext=null;window.DokkaebiCore?.setLevel(0);window.hudCharts?.wave.level(0)}
let streamConnection=null,retryTimer=null,retryDelay=1000;
function connectEvents(){clearTimeout(retryTimer);streamConnection?.close();const es=new EventSource(url('/events'));streamConnection=es;es.onopen=()=>{retryDelay=1000;syncServerState();$('signal').classList.remove('reconnecting');$('signal').classList.add('live')};es.onerror=e=>{if(e.data)return;es.close();$('signal').classList.remove('live');$('signal').classList.add('reconnecting');$('signal').title=t('connection.retrying');retryTimer=setTimeout(connectEvents,retryDelay);retryDelay=Math.min(30000,retryDelay*2)};['status','user','delta','message','tool','approval','approval_end','context','mode','error','metrics','region','rules','session','fallback','window','accounts','verify'].forEach(type=>es.addEventListener(type,e=>{if(!e.data)return;try{event(type,JSON.parse(e.data))}catch{console.warn('HUD event could not be rendered:',type)}}))}
window.addEventListener('pagehide',()=>{clearTimeout(retryTimer);streamConnection?.close();stopMeter()});



function syncModel(id){if(!id)return;selectedModelId=id;const label=modelLabel(id);$('selectedModel').textContent=label;$('headerModel').textContent=label;$('model').textContent=label;document.querySelectorAll('[data-model]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.model===id)))}
async function loadModels(){const menu=$('modelMenu');try{const data=demo?{models:[{id:'demo-server',label:'vLLM · Example',kind:'openai',available:true},{id:'claude-sonnet',label:'Claude Sonnet · '+t('model.subscription'),kind:'subscription',available:false,reason:t('demo.noConnection')},{id:'claude-opus',label:'Claude Opus · '+t('model.subscription'),kind:'subscription',available:false,reason:t('demo.noConnection')},{id:'claude-fable',label:'Claude Fable · '+t('model.subscription'),kind:'subscription',available:false,reason:t('demo.noConnection')},{id:'codex-sol',label:'Sol · '+t('model.subscription'),kind:'subscription',available:false,reason:t('demo.noConnection')},{id:'codex-astra',label:'Astra · '+t('model.subscription'),kind:'subscription',available:false,reason:t('demo.noConnection')},{id:'gemini-hydrogen',label:'Gemini Hydrogen · '+t('model.cloud'),kind:'cloud',available:false,reason:t('model.keyRequired')}]}:await api('/api/models');menu.replaceChildren();const groups=[['endpoints.myServers',[]],['model.subscription',[]],['model.cloud',[]]];for(const model of data.models||[]){const subscription=model.kind==='subscription'||/^(claude-|codex-)/.test(model.id);const cloud=model.kind==='cloud'||model.kind==='gemini'||/^gemini-/.test(model.id);groups[subscription?1:cloud?2:0][1].push(model)}for(const [key,models] of groups){if(!models.length)continue;const heading=document.createElement('h4');heading.className='model-group';heading.textContent=t(key);menu.append(heading);for(const model of models){const row=document.createElement('div');row.className='model-option';row.title=model.reason||'';const b=document.createElement('button');b.type='button';b.dataset.model=model.id;b.textContent=modelLabel(model.id,model.label||model.name);b.disabled=model.available!==true;b.title=model.reason||'';b.setAttribute('aria-pressed',String(selectedModelId===model.id));b.onclick=async()=>{if(state!=='idle'||approval){notice(t('model.busy'));return}b.disabled=true;try{const result=await api('/api/model',{id:model.id});if(result.ok){syncModel(result.model||model.id);$('modelPicker').open=false;notice(t('model.changed'))}}catch{}finally{b.disabled=model.available!==true}};row.append(b);if(key==='model.cloud'){const badge=document.createElement('span');badge.className='cloud-badge';badge.textContent=t('model.privacy');row.append(badge)}if(!model.available&&model.reason){const reason=document.createElement('small');reason.textContent=model.reason;row.append(reason)}menu.append(row)}}if(selectedModelId)syncModel(selectedModelId);if(!menu.childElementCount)menu.textContent=t('model.empty')}catch{menu.textContent=t('model.error')}}
$('modelPicker').addEventListener('toggle',()=>{if($('modelPicker').open)loadModels()});document.addEventListener('click',e=>{if(!$('modelPicker').contains(e.target))$('modelPicker').open=false});loadModels();

function approvalEnterAction(target,inputText,risk,repeat){if(repeat)return 'block';if(risk==='high'&&target?.closest?.('#approvalAllow'))return 'block';if(target?.closest?.('button'))return 'native';if(target?.closest?.('#approval'))return risk==='high'?'block':'allow';if(target?.isContentEditable||target?.closest?.('summary,select,a,[role="button"]'))return 'native';return risk!=='high'&&!String(inputText).trim()?'allow':'block'}
function applyPolicy(policy){if(typeof policy.allow_remembered_approvals==='boolean')uiPolicy.allow_remembered_approvals=policy.allow_remembered_approvals;uiPolicy.voice=policy.voice!==false;uiPolicy.force_ask=policy.force_ask===true;uiPolicy.allow_auto=policy.allow_auto!==false;renderSuggestions(currentSuggestions);const reason=!uiPolicy.voice?t('policy.voice'):!userSettings.voice?t('voice.unavailable'):!Speech?t('voice.unsupported'):'';for(const id of ['mic','orb']){$(id).disabled=!!reason;$(id).title=reason||t('voice.input');$(id).setAttribute('aria-disabled',String(!!reason))}const auto=document.querySelector('[data-mode="auto"]');if(auto){auto.disabled=uiPolicy.force_ask||!uiPolicy.allow_auto;auto.title=auto.disabled?t('policy.ask'):''}if(!uiPolicy.voice||!userSettings.voice){$('voice').textContent=t('policy.disabled');cancelled=true;recognition?.abort();stopMeter();stopVoiceOutput();if(voiceModeActive)exitVoiceMode()}}
function approvalDetails(data){const wrap=document.createElement('div');wrap.className='approval-details';const detail=data.detail;const names={app:t('detail.app'),target:t('detail.target'),text:t('detail.text'),window:t('detail.window'),source:t('detail.source'),action:t('detail.action')};const lines=detail&&typeof detail==='object'?Object.entries(detail).map(([k,v])=>(names[k]||k)+': '+(typeof v==='object'?JSON.stringify(v):String(v))):[String(detail??'')];for(const line of lines){if(!line.trim())continue;const p=document.createElement('p');p.textContent=line;wrap.append(p)}const vision=data.source==='vision'||data.vision===true||detail?.source==='vision'||/화면\s*인식|screen[- ]based|vision[- ]based/i.test(typeof detail==='string'?detail:'');if(vision){const badge=document.createElement('span');badge.className='vision-badge';badge.textContent=t('approval.vision');wrap.append(badge)}return wrap}

function modelLabel(id,fallback){if(fallback)modelLabels.set(id,fallback);return modelLabels.get(id)||(!id||id==='모델 미설정'||id==='모델 미설정 · 로컬 규칙'?t('model.unset'):String(id))}
function refreshLanguage(){renderEndpoints();renderAccounts();updateMiniText();renderPrompts();renderNotifications();renderSessions(sessionState);renderContextHealth(contextHealth);renderSuggestions(currentSuggestions);renderRules(currentRules);renderBudget({});if($('approvalAlways'))$('approvalAlways').textContent=t('approval.always');if(voiceModeActive)refreshVoiceText();$('selectRegion').title=t('composer.region')+' · Ctrl+Shift+S';$('selectRegion').setAttribute('aria-label',t('composer.region'));window.DokkaebiI18n.applyDom();document.title='도깨비 · DOKKAEBI';context(latestContext);event('mode',{mode});event('status',{status:state});applyPolicy(uiPolicy);document.querySelectorAll('[data-lang]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.lang===window.DokkaebiI18n.lang)));if(selectedModelId)syncModel(selectedModelId);if(approval){$('approvalAllow').textContent=t(approval.risk==='high'?'approval.explicitAllow':'approval.allow');$('approvalDeny').textContent=t('approval.deny');if($('approvalTurn'))$('approvalTurn').textContent=t('approval.turn')}window.DokkaebiTour?.mountSettings(window.DokkaebiI18n.lang,t);refreshSettingsPanel();renderDepthMenu();if($('modelPicker').open)loadModels()}
$('languages').onclick=async e=>{const lang=e.target.dataset.lang;if(!lang)return;window.DokkaebiI18n.setLang(lang);try{await api('/api/settings',{lang})}catch{}};
window.addEventListener('dokkaebi:languagechange',refreshLanguage);refreshLanguage();

function refreshSettingsPanel(){if($('visionModel'))$('visionModel').value=userSettings.vision_model;$('miniTopmost').checked=userSettings.miniTopmost!==false;refreshStepLimit();for(const el of document.querySelectorAll('[data-hud-i18n]'))el.textContent=t(el.dataset.hudI18n);$('assistantName').value=userSettings.assistantName;$('voiceEnabled').checked=userSettings.voice;$('voiceEnabled').disabled=!uiPolicy.voice;$('autoVoice').checked=userSettings.autoVoiceSend;$('defaultMode').value=userSettings.defaultMode;for(const option of $('defaultMode').options)option.textContent=t(option.value==='auto'?'mode.basic':'mode.cautious');const option=$('defaultMode').querySelector('option[value="auto"]');option.disabled=uiPolicy.force_ask||!uiPolicy.allow_auto;$('defaultMode').disabled=uiPolicy.force_ask||!uiPolicy.allow_auto;$('council').checked=userSettings.council;$('claudeSubscription').checked=userSettings.subscriptions?.claude===true;$('codexSubscription').checked=userSettings.subscriptions?.codex===true;$('guideLink').href=url('/docs/guide/'+window.DokkaebiI18n.lang);$('policySummary').textContent=[!uiPolicy.voice?'🔒 '+t('voice.label'):'',(uiPolicy.force_ask||!uiPolicy.allow_auto)?'🔒 '+t('mode.cautious'):''].filter(Boolean).join(' · ')||t('settings.unlocked');const replay=$('dokkaebi-tour-replay');if(replay)$('guideSettings').append(replay)}
function applyName(){const welcome=document.querySelector('#history article label[data-i18n="welcome.ready"]');if(welcome){welcome.removeAttribute('data-i18n');welcome.dataset.assistantSpeaker='true';welcome.textContent=userSettings.assistantName}const brand=document.querySelector('.brand strong');brand.removeAttribute('data-i18n');brand.textContent=userSettings.assistantName;document.querySelectorAll('[data-assistant-speaker]').forEach(el=>el.textContent=userSettings.assistantName);event('status',{status:state})}
async function saveAllSettings(){const name=$('assistantName').value.trim();if(!name||Array.from(name).length>16){$('settingsFeedback').textContent=t('settings.nameHint');$('assistantName').focus();return}const next={...userSettings,assistantName:name,lang:window.DokkaebiI18n.lang,voice:$('voiceEnabled').checked,autoVoiceSend:$('autoVoice').checked,defaultMode:$('defaultMode').value,council:$('council').checked,maxSteps:$('unlimitedSteps').checked?'unlimited':clampSteps($('maxStepsNumber').value)};delete next.tourDone;delete next.tourVersion;try{await api('/api/settings',next);Object.assign(userSettings,next);if(userSettings.maxSteps==='unlimited')userSettings.maxSteps=null;applyName();applyPolicy(uiPolicy);$('settingsFeedback').textContent=t('settings.saved')}catch{$('settingsFeedback').textContent=t('error.request')}}
$('saveSettings').onclick=saveAllSettings;$('revokeVoice').onclick=()=>{save('dokkaebi.voiceConsent','no');cancelled=true;recognition?.abort();stopMeter();$('settingsFeedback').textContent=t('settings.revoke')};$('prefs').addEventListener('cancel',e=>{e.preventDefault();$('prefs').close()});$('input').addEventListener('input',()=>{$('input').style.height='auto';$('input').style.height=Math.min(180,$('input').scrollHeight)+'px'});
function renderDepthMenu(){const root=$('depthMenu');root.replaceChildren();$('depthLabel').textContent=t('depth.'+userSettings.depth);for(const value of ['fast','balanced','deep']){const b=document.createElement('button');b.type='button';b.setAttribute('role','menuitemradio');b.setAttribute('aria-checked',String(userSettings.depth===value));const title=document.createElement('strong');title.textContent=(userSettings.depth===value?'✓ ':'')+t('depth.'+value);const desc=document.createElement('small');desc.textContent=t('depth.'+value+'Help');b.append(title,desc);b.onclick=async()=>{try{await api('/api/settings',{depth:value});userSettings.depth=value;renderDepthMenu();$('depthPicker').open=false}catch{}};root.append(b)}}
for(const id of ['modelPicker','depthPicker']){$(id).addEventListener('keydown',e=>{if(!['ArrowDown','ArrowUp','Escape'].includes(e.key))return;e.preventDefault();e.stopPropagation();if(e.key==='Escape'){$(id).open=false;$(id).querySelector('summary').focus();return}$(id).open=true;const buttons=Array.from($(id).querySelectorAll('button:not(:disabled)'));if(!buttons.length)return;const i=buttons.indexOf(document.activeElement);buttons[(i+(e.key==='ArrowDown'?1:-1)+buttons.length)%buttons.length].focus()})}
document.addEventListener('keydown',e=>{if(!approval||$('prefs').open||$('sessionsDrawer').open||e.key!=='Tab')return;const items=Array.from($('approval').querySelectorAll('button:not(:disabled),input:not(:disabled)'));if(!items.length)return;const index=items.indexOf(document.activeElement);e.preventDefault();items[index<0?(e.shiftKey?items.length-1:0):(index+(e.shiftKey?-1:1)+items.length)%items.length].focus()},true);
renderDepthMenu();applyName();if(!demo)api('/api/settings').then(saved=>{for(const k of Object.keys(userSettings))if(saved[k]!==undefined)userSettings[k]=saved[k];if(!params.has('lang')&&saved.lang)window.DokkaebiI18n.setLang(saved.lang);applyName();refreshSettingsPanel();renderDepthMenu();applyPolicy(uiPolicy);initializeTour(saved);miniChosen=saved.miniMode==='mini';if(miniChosen)requestWindow(approval||miniAlerts.size?'mini_expanded':'mini')}).catch(()=>{});if(demo)initializeTour({});

function updateRegion(raw,force=false){if(!raw?.rect||!Array.isArray(raw.rect)||raw.rect.length!==4||!raw.rect.every(Number.isFinite)){selectedRegion=null;clearTimeout(regionTimer);return}const key=JSON.stringify([raw.rect,raw.at??null]);if(!force&&selectedRegion?.key===key)return;clearTimeout(regionTimer);selectedRegion={...raw,key,expires:Date.now()+300000,expired:false,preview:null};regionTimer=setTimeout(expireRegion,300000)}
function expireRegion(){if(!selectedRegion)return;selectedRegion.expired=true;renderRegion();suggestions(!!latestContext.window);notice(t('region.expired'))}
function renderRegion(){$('regionContext')?.remove();if(!selectedRegion)return;const panel=document.createElement('div');panel.id='regionContext';panel.className='region-context'+(selectedRegion.expired?' expired':'');const [l,top,r,b]=selectedRegion.rect,button=document.createElement('button');button.type='button';button.className='region-chip';button.textContent=t('region.label')+' · '+(selectedRegion.app||selectedRegion.window?.app||t('region.unknownApp'))+' · '+Math.round(r-l)+'×'+Math.round(b-top);button.title=t('region.clear')+' · ('+l+', '+top+')–('+r+', '+b+')';button.onclick=clearRegion;panel.append(button);if(!demo&&!selectedRegion.preview){const img=document.createElement('img');img.width=240;img.className='region-thumb';img.alt=t('region.preview');img.referrerPolicy='no-referrer';img.src=url('/api/region/thumb')+'&v='+Date.now();img.onerror=()=>{img.hidden=true};selectedRegion.preview=img}if(selectedRegion.preview){selectedRegion.preview.alt=t('region.preview');panel.append(selectedRegion.preview)}if(selectedRegion.expired){const text=document.createElement('p');text.className='hint';text.textContent=t('region.expired');panel.append(text)}$('context').append(panel)}
function handleRegion(data){regionVersion++;if(data.rect){updateRegion({...data,...data.window},true);renderRegion();suggestions(true);if(data.reason==='click')notice(t('region.small'));$('input').focus()}else if(['cleared','expired'].includes(data.reason)){if(data.reason==='expired')expireRegion();else{updateRegion(null);renderRegion();suggestions(!!latestContext.window)}}else if(['cancel','timeout'].includes(data.reason)){notice(t('region.cancelled'));$('input').focus()}else if(data.reason==='error')notice(t('region.failed'))}
async function startRegion(){if(regionRequest||state!=='idle'||approval||$('prefs').open)return;regionRequest=true;const version=regionVersion;event('status',{status:'selecting'});try{const result=await api('/api/region',{});if(demo)handleRegion({rect:[100,100,500,300],reason:'selected',window:{app:'Demo'}});else if(version===regionVersion)handleRegion(result)}catch{notice(t('region.failed'))}finally{regionRequest=false;if(state==='selecting')event('status',{status:'idle'})}}
async function clearRegion(){try{const result=await api('/api/region/clear',{});if(result.ok===false)throw Error();updateRegion(null);if(latestContext.region)latestContext={...latestContext,region:null};renderRegion();suggestions(!!latestContext.window);$('input').focus()}catch{notice(t('error.request'))}}
$('selectRegion').onclick=startRegion;document.addEventListener('keydown',e=>{if(e.ctrlKey&&e.shiftKey&&(e.code==='KeyS'||e.key.toLowerCase()==='s')&&!e.isComposing){e.preventDefault();if(!e.repeat)startRegion()}},true);
function approvalRemaining(data){if(typeof data.expires==='string')return Math.max(0,(Date.parse(data.expires)-Date.now())/1000)||0;if(Number.isFinite(data.remaining_ms))return Math.max(0,data.remaining_ms/1000);for(const key of ['remaining_s','remaining_seconds','remaining','expires_in'])if(Number.isFinite(data[key]))return Math.max(0,data[key]);if(Number.isFinite(data.expires_at))return Math.max(0,(data.expires_at>1e12?data.expires_at:data.expires_at*1000)-Date.now())/1000;return data.restored?0:60}
async function syncServerState(){const revision=stateRevision;try{const snapshot=await api('/api/state');if(revision!==stateRevision)return;applyPolicy(snapshot.policy||{});renderBudget(snapshot.budget||{limit:Object.prototype.hasOwnProperty.call(snapshot,'effective_max_steps')?snapshot.effective_max_steps:userSettings.maxSteps,admin_cap:snapshot.admin_cap??null});event('mode',{mode:snapshot.mode});event('status',{status:snapshot.status});context(snapshot.context||{});syncModel(snapshot.model);restoreStateSnapshot(snapshot)}catch{}}
function refreshVoiceText(){$('voiceModeTitle').textContent=userSettings.assistantName+' · '+t('voice.modeTitle');$('closeVoiceMode').title=t('voice.modeClose');$('closeVoiceMode').setAttribute('aria-label',t('voice.modeClose'));$('voiceExitHint').textContent=t('voice.modeExit');$('voiceTranscript').textContent=$('voiceTranscript').textContent||t('voice.modeHint');renderVoiceStatus(state)}
function enterVoiceMode(){if(voiceModeActive)return;expandMini('voice');voiceModeActive=true;voiceReturnFocus=document.activeElement;const core=document.querySelector('main > .core');voicePlaceholder=document.createComment('Dokkaebi voice return point');core.parentNode.insertBefore(voicePlaceholder,core);$('voiceStage').append(core);$('voiceMode').hidden=false;document.querySelector('header').inert=true;document.querySelector('main').inert=true;document.querySelector('footer').inert=true;refreshVoiceText();$('closeVoiceMode').focus();window.dispatchEvent(new Event('resize'))}
function exitVoiceMode(){if(!voiceModeActive)return;voiceModeActive=false;voiceGeneration++;cancelled=true;recognition?.abort();stopMeter();stopVoiceOutput();const core=$('voiceStage').querySelector('.core');if(voicePlaceholder&&core)voicePlaceholder.replaceWith(core);voicePlaceholder=null;$('voiceMode').hidden=true;for(const el of document.querySelectorAll('header,main,footer'))el.inert=false;window.dispatchEvent(new Event('resize'));(voiceReturnFocus?.isConnected?voiceReturnFocus:$('input')).focus();collapseMiniIfSafe()}
function renderVoiceStatus(value){if(!voiceModeActive)return;const captions={idle:'STANDBY',listening:'LISTENING',thinking:'THINKING',acting:'THINKING',deliberating:'THINKING',waiting:'AWAITING APPROVAL',speaking:'SPEAKING'};$('voiceModeStatus').textContent=captions[value]||'STANDBY';$('voiceToggle').textContent=t(value==='listening'?'voice.modeStop':'voice.modeStart');if(window.DokkaebiCore&&window.hudCoreMounted)setCoreState(value==='speaking'?'acting':value)}
function stopVoiceOutput(){voiceGeneration++;if(voiceUtterance){window.speechSynthesis?.cancel();voiceUtterance=null}}
function speakVoice(text){if(!voiceModeActive||!userSettings.voice||!uiPolicy.voice)return;$('voiceReply').textContent=String(text||'');if(!window.speechSynthesis||!window.SpeechSynthesisUtterance||!text)return;stopVoiceOutput();const generation=voiceGeneration;const utterance=new SpeechSynthesisUtterance(String(text).replace(/[*_#]/g,''));voiceUtterance=utterance;utterance.lang=window.DokkaebiI18n.speechLanguage();utterance.onstart=()=>{if(generation===voiceGeneration)renderVoiceStatus('speaking')};utterance.onend=utterance.onerror=()=>{if(generation===voiceGeneration){voiceUtterance=null;renderVoiceStatus(state)}};try{speechSynthesis.speak(utterance)}catch{voiceUtterance=null;renderVoiceStatus(state)}}
$('closeVoiceMode').onclick=()=>{exitVoiceMode();cancel()};$('voiceToggle').onclick=()=>{if(state==='listening')recognition?.stop();else startVoice()};document.addEventListener('keydown',e=>{if(e.ctrlKey&&e.shiftKey&&e.code==='KeyV'&&!e.isComposing){e.preventDefault();if(!e.repeat)startVoice()}if(voiceModeActive&&e.key==='Tab'){const items=[$('closeVoiceMode'),$('voiceToggle')];const i=items.indexOf(document.activeElement);e.preventDefault();items[i<0?0:(i+(e.shiftKey?-1:1)+items.length)%items.length].focus()}},true);

for(const [id,provider] of [['claudeSubscription','claude'],['codexSubscription','codex']]){$(id).onchange=async()=>{const enabled=$(id).checked;if(enabled&&!confirm(t('settings.subscriptionConsent'))){$(id).checked=false;return}$(id).disabled=true;try{await api('/api/settings',{subscriptions:{[provider]:enabled}});userSettings.subscriptions={...userSettings.subscriptions,[provider]:enabled};await loadModels();$('settingsFeedback').textContent=t('settings.saved')}catch{$(id).checked=userSettings.subscriptions?.[provider]===true;$('settingsFeedback').textContent=t('error.request')}finally{$(id).disabled=false}}}

// Server settings are authoritative across random-port origins. Local storage is migration only.
function initializeTour(saved){if(tourBootstrapStarted)return;tourBootstrapStarted=true;tourPersisted=saved.tourDone===true||Number(saved.tourVersion)>=2;if(tourPersisted){userSettings.tourDone=true;userSettings.tourVersion=Math.max(2,Number(saved.tourVersion)||0);save('dokkaebi.tour.v2.complete','yes');return}if(stored('dokkaebi.tour.v2.complete')==='yes'){persistTourDone();return}window.DokkaebiTour?.start(window.DokkaebiI18n.lang,t)}
async function persistTourDone(){userSettings.tourDone=true;userSettings.tourVersion=2;save('dokkaebi.tour.v2.complete','yes');if(tourPersisted)return;if(tourSaveInFlight)return tourSaveInFlight;tourSaveInFlight=(async()=>{try{await api('/api/settings',{tourDone:true,tourVersion:2},{keepalive:true});tourPersisted=true}catch{$('settingsFeedback').textContent=t('error.request')}finally{tourSaveInFlight=null}})();return tourSaveInFlight}
window.addEventListener('dokkaebi:tourcomplete',persistTourDone);
// Compatibility with the current GUIDE build: completion removes its root and writes this marker.
const tourObserver=new MutationObserver(records=>{const removed=records.some(record=>Array.from(record.removedNodes).some(node=>node.nodeType===1&&(node.matches?.('.dokkaebi-tour')||node.querySelector?.('.dokkaebi-tour'))));if(removed&&stored('dokkaebi.tour.v2.complete')==='yes')persistTourDone()});tourObserver.observe(document.body,{childList:true,subtree:true});


function capTool(value,max=120){const text=String(value??'').replace(/(?:\d[ -]?){13,19}/g,'••••');return text.length>max?text.slice(0,max-1)+'…':text}
function maskedArgs(args){if(!args||typeof args!=='object')return '';const sensitive=/password|passwd|secret|card|cvv|cvc|비밀번호|카드|암호/i;const targetSensitive=Object.entries(args).some(([key,v])=>sensitive.test(key)||(['target','target_id','field','name'].includes(key)&&sensitive.test(String(v))));return Object.entries(args).slice(0,6).map(([key,v])=>{const raw=typeof v==='object'?'[…]':String(v??'');const masked=/^[*•●\s…]+$/.test(raw);return capTool(key,30)+': '+((sensitive.test(key)||(targetSensitive&&/text|value|input/i.test(key)))&&!masked?'••••':capTool(raw,90))}).join(' · ')}
function rememberTool(d){const old=toolDisplay.get(d.id)||{started:performance.now(),args:''};if(d.args)old.args=maskedArgs(d.args);if(d.auto_rule)old.autoRule=d.auto_rule;if(d.phase!=='start'){const supplied=d.ms??d.duration_ms??d.elapsed_ms;old.ms=Number.isFinite(supplied)?Math.max(0,supplied):Math.max(0,performance.now()-old.started)}toolDisplay.set(d.id,old)}
function appendToolMeta(row,d){appendVerification(row,d.id);row.title=[d.label,d.detail,toolDisplay.get(d.id)?.args].filter(Boolean).join(' · ');compactActivity();const record=toolDisplay.get(d.id);if(!record)return;if(record.args){const text=document.createElement('span');text.className='tool-args';text.textContent=capTool(record.args,240);row.append(text)}const ms=document.createElement('span');ms.className='tool-ms';ms.textContent=Math.round(record.ms??Math.max(0,performance.now()-record.started))+' ms';row.append(ms);row.dataset.phase=d.phase||'';if(record.autoRule){const badge=document.createElement('span');badge.className='auto-rule-badge';badge.textContent=t('rules.auto');badge.title=String(record.autoRule.summary||'');row.append(badge)}}
function showCandidates(data){let names=data.candidates||data.detail_values?.candidates||data.data?.candidates;const text=String(data.text||data.detail||'');if(!names){const prefix=t('server.error.not_found');if(text.startsWith(prefix)){const rest=text.slice(prefix.length).trim();if(rest)names=rest.split(/\s*·\s*/)}if(!names){names=Array.from(text.matchAll(/^\s*(?:[-*]|\d+[.)])\s+([^\n]{1,100})$/gm),m=>m[1])}}if(typeof names==='string')names=names.split(/\s*·\s*/);if(!Array.isArray(names))return;const values=[...new Set(names.map(v=>typeof v==='string'?v:v?.name||v?.label||'').filter(v=>v&&v.length<=120&&!/[\r\n]/.test(v)))].slice(0,8);if(!values.length)return;$('candidateSuggestions')?.remove();const root=document.createElement('div');root.id='candidateSuggestions';for(const name of values){const button=document.createElement('button');button.type='button';const safe=capTool(name,120);button.textContent=safe;button.onclick=()=>{$('input').value=safe+' 눌러';$('input').dispatchEvent(new Event('input'));$('input').focus()};root.append(button)}$('suggestions').before(root)}

function clampSteps(value){const ceiling=Number.isFinite(currentBudget.admin_cap)?Math.min(200,Math.max(0,currentBudget.admin_cap)):200;const floor=Math.min(5,ceiling);return Math.min(ceiling,Math.max(floor,Math.round(Number(value)||20)))}
function refreshStepLimit(){const ceiling=Number.isFinite(currentBudget.admin_cap)?Math.min(200,Math.max(0,currentBudget.admin_cap)):200;const unlimited=userSettings.maxSteps===null||userSettings.maxSteps==='unlimited';$('unlimitedSteps').checked=unlimited;const value=clampSteps(unlimited?20:userSettings.maxSteps);for(const id of ['maxSteps','maxStepsNumber']){$(id).min=Math.min(5,ceiling);$(id).max=ceiling;$(id).value=value;$(id).disabled=unlimited||ceiling<5;$(id).setAttribute('aria-label',t('budget.setting'))}$('stepAdminCap').hidden=!Number.isFinite(currentBudget.admin_cap);$('stepAdminCap').textContent=t('budget.admin')+' '+currentBudget.admin_cap}
function renderBudget(data){if(Object.prototype.hasOwnProperty.call(data,'limit')&&data.limit===null)currentBudget.limit=null;for(const key of ['used','limit'])if(Number.isFinite(data[key]))currentBudget[key]=Math.max(0,data[key]);if(Object.prototype.hasOwnProperty.call(data,'admin_cap'))currentBudget.admin_cap=Number.isFinite(data.admin_cap)?data.admin_cap:null;if(typeof data.stopped==='boolean')currentBudget.stopped=data.stopped;$('budgetCounter').textContent=currentBudget.limit===null?t('activity.budgetUnlimited',{used:Math.ceil(currentBudget.used)}):t('budget.counter')+' '+Math.ceil(currentBudget.used)+'/'+currentBudget.limit;$('budgetCounter').title=t('budget.counter')+' '+currentBudget.used.toFixed(2)+(currentBudget.limit===null?' · '+t('settings.maxSteps.unlimited'):'/'+currentBudget.limit)+' · '+t('budget.help');refreshStepLimit();if(currentBudget.stopped&&currentBudget.limit!==null)showContinue();else if(data.stopped===false)$('continueSuggestions')?.remove()}
function showContinue(){if($('continueTask'))return;const root=document.createElement('div');root.id='continueSuggestions';const button=document.createElement('button');button.type='button';button.id='continueTask';button.textContent=t('budget.continue');button.disabled=state!=='idle'||!!approval;button.onclick=async()=>{if(state!=='idle'||approval)return;button.disabled=true;try{await api('/api/chat',{text:'계속',lang:window.DokkaebiI18n.lang,depth:userSettings.depth});root.remove()}catch{button.disabled=false}};root.append(button);$('suggestions').before(root)}
for(const id of ['maxSteps','maxStepsNumber'])$(id).addEventListener('input',()=>{const value=clampSteps($(id).value);$('maxSteps').value=value;$('maxStepsNumber').value=value});
renderBudget({});

function approvalReason(reason){if(typeof reason==='object'&&reason)return reason.key?t(reason.key,reason.params||reason.values||{}):'';return t(String(reason))}
function renderRules(data){currentRules={allowed:data.allowed!==false,rules:Array.isArray(data.rules)?data.rules:[]};$('rulesPolicy').hidden=currentRules.allowed;$('rulesPolicy').textContent=t('rules.disabled');const list=$('approvalRulesList');list.replaceChildren();if(!currentRules.rules.length){const p=document.createElement('p');p.className='setting-help';p.textContent=t('rules.empty');list.append(p);return}for(const rule of currentRules.rules){const row=document.createElement('div');row.className='approval-rule-row';const title=document.createElement('p');title.textContent=String(rule.summary||'');const meta=document.createElement('small');const last=Number.isFinite(rule.last_used)?window.DokkaebiI18n.formatDate(new Date(rule.last_used*1000))+' '+window.DokkaebiI18n.formatTime(new Date(rule.last_used*1000)):'—';meta.textContent=t('rules.used')+' '+(Number(rule.uses)||0)+' · '+t('rules.last')+' '+last;const controls=document.createElement('div');const enabled=document.createElement('input');enabled.type='checkbox';enabled.checked=rule.enabled===true;enabled.disabled=!currentRules.allowed;enabled.setAttribute('aria-label',String(rule.summary||''));enabled.onchange=async()=>{enabled.disabled=true;try{await api('/api/approval-rules/'+encodeURIComponent(rule.id),{enabled:enabled.checked});await loadRules()}catch{enabled.checked=rule.enabled===true;enabled.disabled=!currentRules.allowed}};const remove=document.createElement('button');remove.type='button';remove.textContent=t('rules.delete');remove.onclick=async()=>{remove.disabled=true;try{await api('/api/approval-rules/'+encodeURIComponent(rule.id),undefined,{method:'DELETE'});await loadRules()}catch{remove.disabled=false}};controls.append(enabled,remove);row.append(title,meta,controls);list.append(row)}}
async function loadRules(){try{const result=demo?currentRules:await api('/api/approval-rules');renderRules(result)}catch{$('approvalRulesList').textContent=t('error.request')}}
renderRules(currentRules);

function setCoreState(value){if(!window.DokkaebiCore||!window.hudCoreMounted)return;const next=value==='waiting'&&!approval?'idle':value;const previous=$('orb').querySelector('canvas')?.dataset.state;window.DokkaebiCore.setState(next,next==='idle'||(previous==='waiting'&&next!=='waiting'));}

function renderSuggestions(data){currentSuggestions={allowed:data?.allowed!==false,suggestions:Array.isArray(data?.suggestions)?data.suggestions:[]};const section=$('approvalSuggestions');section.hidden=!currentSuggestions.allowed||uiPolicy.force_ask||uiPolicy.allow_remembered_approvals===false;const list=$('approvalSuggestionsList');list.replaceChildren();if(section.hidden)return;section.querySelector('h4').textContent=t('settings.suggestions.title');if(!currentSuggestions.suggestions.length){const empty=document.createElement('p');empty.className='setting-help';empty.textContent=t('settings.suggestions.empty');list.append(empty);return}for(const item of currentSuggestions.suggestions.slice(0,10)){if(typeof item.key!=='string'||typeof item.summary!=='string')continue;const row=document.createElement('div');row.className='approval-rule-row approval-suggestion-row';const title=document.createElement('p');title.textContent=item.summary;const meta=document.createElement('small');const date=new Date(item.last_used);const last=Number.isFinite(date.getTime())?window.DokkaebiI18n.formatDate(date)+' '+window.DokkaebiI18n.formatTime(date):'—';meta.textContent=t('rules.used')+' '+(Number(item.approved_count)||0)+' · '+t('rules.last')+' '+last;const controls=document.createElement('div');const accept=document.createElement('input');accept.type='checkbox';accept.setAttribute('role','switch');accept.setAttribute('aria-label',t('approval.always')+' · '+item.summary);const dismiss=document.createElement('button');dismiss.type='button';dismiss.textContent=t('settings.suggestions.dismiss');const act=async kind=>{accept.disabled=true;dismiss.disabled=true;try{await api('/api/approval-suggestions/'+encodeURIComponent(item.key)+'/'+kind,{});currentSuggestions.suggestions=currentSuggestions.suggestions.filter(x=>x.key!==item.key);renderSuggestions(currentSuggestions);await loadSuggestions();if(kind==='accept')await loadRules()}catch{accept.checked=false;accept.disabled=false;dismiss.disabled=false}};accept.onchange=()=>act('accept');dismiss.onclick=()=>act('dismiss');controls.append(accept,dismiss);row.append(title,meta,controls);list.append(row)}}
async function loadSuggestions(){try{renderSuggestions(demo?currentSuggestions:await api('/api/approval-suggestions'))}catch{$('approvalSuggestionsList').textContent=t('error.request')}}
renderSuggestions(currentSuggestions);

$('unlimitedSteps').onchange=()=>{for(const id of ['maxSteps','maxStepsNumber'])$(id).disabled=$('unlimitedSteps').checked||(Number.isFinite(currentBudget.admin_cap)&&currentBudget.admin_cap<5);};

function renderContextHealth(data){contextHealth={...contextHealth,...data};const percent=Math.min(100,Math.max(0,Number(contextHealth.percent)||0));$('contextMeter').textContent=t('context.meter',{percent});$('contextMeter').title=t('context.estimated')+' · '+(contextHealth.state==='compacting'?t('context.compacting'):t('context.meter',{percent}));$('contextProgress').value=percent;$('contextProgress').setAttribute('aria-label',t('context.meter',{percent}));$('contextMeter').classList.toggle('compacting',contextHealth.state==='compacting');}
function renderSessions(data){for(const el of $('sessionsDrawer').querySelectorAll('[data-hud-i18n]'))el.textContent=t(el.dataset.hudI18n);$('sessionSearch').placeholder=t('session.search');$('sessionSearch').setAttribute('aria-label',t('session.search'));$('promptText').placeholder=t('prompts.text');$('promptText').setAttribute('aria-label',t('prompts.text'));if(data)sessionState={active_id:data.active_id??sessionState.active_id,sessions:Array.isArray(data.sessions)?data.sessions:sessionState.sessions};$('sessionsTitle').textContent=t('session.title');$('newSession').textContent=t('session.new');$('archivedSessionsLabel').textContent=t('session.archived');$('openSessions').title=t('session.title');$('openSessions').setAttribute('aria-label',t('session.title'));const list=$('sessionsList');list.replaceChildren();if(!sessionState.sessions.length){const empty=document.createElement('p');empty.className='setting-help';empty.textContent=t('session.empty');list.append(empty);return}for(const item of sessionState.sessions){if($('sessionSearch').value&&!String(item.title||'').toLocaleLowerCase().includes($('sessionSearch').value.toLocaleLowerCase()))continue;if($('starredSessions').checked&&!item.starred)continue;const row=document.createElement('article');row.className='session-row';row.classList.toggle('active',item.id===sessionState.active_id);const title=document.createElement('button');title.type='button';title.className='session-title';title.textContent=item.title||t('session.new');title.onclick=()=>previewSession(item.id);const meta=document.createElement('small');meta.textContent=(item.status==='archived'?t('session.archived'):t('session.active'))+' · '+t('session.execution.'+(item.execution||'idle'))+' · '+sessionDate(item.updated);const actions=document.createElement('div');actions.className='session-actions';const star=document.createElement('button');star.type='button';star.textContent=item.starred?'★':'☆';star.title=t(item.starred?'session.unstar':'session.star');star.setAttribute('aria-label',star.title);star.setAttribute('aria-pressed',String(!!item.starred));star.onclick=async()=>{star.disabled=true;try{await api('/api/sessions/'+encodeURIComponent(item.id)+'/star',{starred:!item.starred});await loadSessions()}catch{star.disabled=false}};actions.append(star);if(item.id===sessionState.active_id){const current=document.createElement('span');current.className='session-current';current.textContent=t('session.current');actions.append(current)}if(item.status==='archived'){const view=document.createElement('button');view.type='button';view.textContent=t('session.view');view.title=t('session.readOnly');view.onclick=()=>previewSession(item.id);actions.append(view)}if(item.status!=='archived'){for(const action of ['switch','rename','archive']){if(action==='switch'&&item.id===sessionState.active_id)continue;const button=document.createElement('button');button.type='button';button.textContent=t('session.'+action);button.onclick=async()=>{if(action==='rename'){editor.hidden=!editor.hidden;if(!editor.hidden)name.focus();return}button.disabled=true;try{await sessionAction(action,item.id)}catch{button.disabled=false}};actions.append(button)}}const editor=document.createElement('form');editor.className='session-rename';editor.hidden=true;const name=document.createElement('input');name.value=item.title||'';name.maxLength=120;name.placeholder=t('session.titlePlaceholder');name.setAttribute('aria-label',t('session.titlePlaceholder'));const saveButton=document.createElement('button');saveButton.type='submit';saveButton.textContent=t('session.rename');editor.append(name,saveButton);editor.onsubmit=async e=>{e.preventDefault();const value=name.value.trim();if(!value)return;saveButton.disabled=true;try{await api('/api/sessions/'+encodeURIComponent(item.id),{title:value},{method:'PATCH'});await loadSessions()}catch{saveButton.disabled=false}};row.append(title,meta,actions,editor);list.append(row)}}
async function loadSessions(){const sequence=++searchSequence;try{const query=new URLSearchParams({archived:$('showArchivedSessions').checked?'1':'0',starred:$('starredSessions').checked?'1':'0',q:$('sessionSearch').value});const data=demo?sessionState:await api('/api/sessions?'+query);if(sequence===searchSequence)renderSessions(data)}catch{if(sequence===searchSequence)$('sessionFeedback').textContent=t('error.request')}}
async function previewSession(id){const version=++sessionLoadVersion;try{const item=await api('/api/sessions/'+encodeURIComponent(id));if(version!==sessionLoadVersion)return;const root=$('sessionPreview');root.replaceChildren();const title=document.createElement('h3');title.textContent=item.title||t('session.new');root.append(title);if(item.read_only||item.status==='archived'){const note=document.createElement('p');note.className='session-readonly';note.textContent=t('session.readOnly');root.append(note)}if(item.handoff){const note=document.createElement('p');note.className='session-handoff';note.textContent=item.handoff;root.append(note)}for(const message of item.history||[]){const article=document.createElement('article');const label=document.createElement('small');label.textContent=message.role==='user'?t('chat.you'):userSettings.assistantName;const body=document.createElement('p');body.textContent=String(message.content||'');article.append(label,body);root.append(article)}root.hidden=false;}catch{$('sessionFeedback').textContent=t('error.request')}}
async function sessionAction(action,id){if(state!=='idle'||approval){await api('/api/cancel',{});}const result=await api(action==='new'?'/api/sessions':'/api/sessions/'+encodeURIComponent(id)+'/'+action,{});if(result?.id&&['new','switch'].includes(action))await handleSessionEvent({active_id:result.id,change:action,session:result});await loadSessions();if(action==='new'||action==='switch')$('sessionsDrawer').close();}
async function handleSessionEvent(data){const previous=sessionState.active_id;sessionState.active_id=data.active_id??previous;if(data.session){const index=sessionState.sessions.findIndex(s=>s.id===data.session.id);if(index<0)sessionState.sessions.unshift(data.session);else sessionState.sessions[index]=data.session;}if(data.change==='handoff'){if(previous!==data.active_id){approval=null;$('approval').hidden=true;const line=add('system',t('session.handoff'));line.classList.add('handoff-line');context({});}renderContextHealth({percent:0,state:'ok'});}else if(previous!==sessionState.active_id&&sessionState.active_id){const version=++sessionLoadVersion;try{const item=await api('/api/sessions/'+encodeURIComponent(sessionState.active_id));if(version!==sessionLoadVersion)return;messages.clear();toolChips.clear();activityRows.clear();toolDisplay.clear();verificationRecords.clear();$('history').replaceChildren();$('activity').replaceChildren();approval=null;$('approval').hidden=true;context({});for(const msg of item.history||[])add(msg.role,msg.content);renderContextHealth({percent:0,state:'ok'});}catch{}}renderSessions(sessionState);if($('sessionsDrawer').open)loadSessions();}
$('openSessions').onclick=()=>{renderSessions(sessionState);loadSessions();loadPrompts();$('sessionsDrawer').showModal()};$('closeSessions').onclick=()=>$('sessionsDrawer').close();$('newSession').onclick=async()=>{try{await sessionAction('new')}catch{$('sessionFeedback').textContent=t('error.request')}};$('showArchivedSessions').onchange=loadSessions;$('sessionsDrawer').addEventListener('keydown',e=>{e.stopPropagation();if(e.key==='Escape'){e.preventDefault();$('sessionsDrawer').close()}});renderSessions(sessionState);renderContextHealth(contextHealth);if(!demo)loadSessions();

function sessionDate(value){const date=new Date(typeof value==='number'?value*1000:value);return Number.isFinite(date.getTime())?window.DokkaebiI18n.formatDate(date)+' '+window.DokkaebiI18n.formatTime(date):'—';}

function restoreStateSnapshot(snapshot){if(snapshot.session_id)sessionState.active_id=snapshot.session_id;const interactions=Array.isArray(snapshot.pending_interactions)?snapshot.pending_interactions:[];const container=$('restoreCards');container.replaceChildren();for(const item of interactions){if(item.session_id&&item.session_id!==sessionState.active_id)continue;if(item.status==='needs_reask'){const note=document.createElement('p');note.className='restore-card';note.textContent=t('session.needsReask');container.append(note)}}container.hidden=!container.childElementCount;if(container.childElementCount){miniAlerts.set('restore',t('session.needsReask'));expandMini('restore')}else miniAlerts.delete('restore');if(Array.isArray(snapshot.notifications)){notificationItems.clear();for(const item of snapshot.notifications)addNotification(item);renderNotifications()}const pending=snapshot.pending_approval;const metadata=pending?interactions.find(x=>x.id===pending.id):null;const session=metadata?.session_id||pending?.session_id;const safe=pending&&(!session||session===sessionState.active_id)&&metadata?.status!=='needs_reask'&&pending.status!=='needs_reask';if(safe){const restored={...pending,restored:true};if(metadata?.expires){const metadataRemaining=Math.max(0,(Date.parse(metadata.expires)-Date.now())/1000)||0;const pendingRemaining=approvalRemaining(restored);restored.expires=new Date(Date.now()+Math.min(metadataRemaining,['expires','expires_at','expires_in','remaining_ms','remaining_s','remaining_seconds','remaining'].some(k=>Object.prototype.hasOwnProperty.call(pending,k))?pendingRemaining:metadataRemaining)*1000).toISOString()}const remaining=approvalRemaining(restored);if(remaining>0){if(approval?.id===pending.id)approval.expires=Math.min(approval.expires,Date.now()+remaining*1000);else event('approval',restored);return}}if(approval){approval=null;$('approval').hidden=true;setCoreState(state)}}
function addNotification(item){const created=Date.parse(item.created),expires=Date.parse(item.expires);if(!Number.isFinite(created)||!Number.isFinite(expires)||expires<=Date.now())return;const key=item.kind+':'+item.created;notificationItems.set(key,{...item,expiresMs:expires});}
function renderNotifications(){const root=$('hudNotifications');root.replaceChildren();for(const [key,item]of notificationItems){if(item.expiresMs<=Date.now()){notificationItems.delete(key);continue}if(item.session_id&&sessionState.active_id&&item.session_id!==sessionState.active_id)continue;const note=document.createElement('p');note.className='hud-notification';note.textContent=t(item.text_key,item.values||{});note.title=window.DokkaebiI18n.formatTime(new Date(item.expiresMs));root.append(note)}root.hidden=!root.childElementCount;}
function showFallback(data){const created=Date.parse(data.created);if(!Number.isFinite(created))return;addNotification({kind:'fallback',session_id:data.session_id,created:data.created,expires:new Date(created+600000).toISOString(),text_key:'model.fallback',values:{from:data.from_model,to:data.to_model}});renderNotifications();}
function renderPrompts(){const root=$('promptsList');root.replaceChildren();if(!promptItems.length){const p=document.createElement('p');p.className='setting-help';p.textContent=t('prompts.empty');root.append(p);return}for(const item of promptItems){const row=document.createElement('div');row.className='prompt-row';const text=document.createElement('p');text.textContent=item.text;const insert=document.createElement('button');insert.type='button';insert.textContent=t('prompts.insert');insert.onclick=()=>{$('input').value=String(item.text||'');$('input').dispatchEvent(new Event('input'));$('sessionsDrawer').close();$('input').focus()};const remove=document.createElement('button');remove.type='button';remove.textContent=t('prompts.delete');remove.onclick=async()=>{remove.disabled=true;try{await api('/api/prompts/'+encodeURIComponent(item.id),undefined,{method:'DELETE'});await loadPrompts()}catch{remove.disabled=false}};row.append(text,insert,remove);root.append(row)}}
async function loadPrompts(){try{const result=demo?{prompts:promptItems}:await api('/api/prompts');promptItems=Array.isArray(result.prompts)?result.prompts:[];renderPrompts()}catch{$('sessionFeedback').textContent=t('error.request')}}
$('savePrompt').onclick=async()=>{const text=$('promptText').value.trim();if(!text||text.length>500)return;$('savePrompt').disabled=true;try{await api('/api/prompts',{text});$('promptText').value='';await loadPrompts()}catch{}finally{$('savePrompt').disabled=false}};$('copyPrompt').onclick=()=>{$('promptText').value=$('input').value.slice(0,500);$('promptText').focus()};$('sessionSearch').oninput=()=>{clearTimeout(searchTimer);searchTimer=setTimeout(loadSessions,180)};$('starredSessions').onchange=loadSessions;setInterval(renderNotifications,1000);

function updateMiniText(){$('miniToggle').title=t(miniChosen?'window.full':'window.mini');$('miniToggle').setAttribute('aria-label',$('miniToggle').title);$('miniLatest').title=t('window.full');$('miniTopmostLabel').textContent=t('window.topmost');$('miniTopmost').checked=userSettings.miniTopmost!==false;renderMiniAlerts();}
function applyWindowState(data){if(!['full','mini','mini_expanded'].includes(data.mode))return;windowMode=data.mode;windowReady=true;document.body.classList.toggle('window-mini',windowMode==='mini');document.body.classList.toggle('window-mini-expanded',windowMode==='mini_expanded');updateMiniText();updateMiniApproval();window.dispatchEvent(new Event('resize'));}
async function requestWindow(mode){const sequence=++windowRequest;windowReady=false;document.body.classList.toggle('window-mini',mode==='mini');document.body.classList.toggle('window-mini-expanded',mode==='mini_expanded');updateMiniApproval();try{const result=await api('/api/window',{mode,topmost:mode!=='full'&&userSettings.miniTopmost!==false});if(sequence!==windowRequest)return;applyWindowState(result?.mode?result:{mode});}catch{if(sequence===windowRequest){windowReady=false;notice(t('error.request'))}}}
function toggleMini(){miniChosen=!miniChosen;userSettings.miniMode=miniChosen?'mini':'full';requestWindow(miniChosen&&(approval||miniAlerts.size)?'mini_expanded':miniChosen?'mini':'full');}
function expandMini(reason){if(!miniChosen)return;if(windowMode!=='mini_expanded'||!windowReady)requestWindow('mini_expanded');renderMiniAlerts();}
function collapseMiniIfSafe(){if(miniChosen&&!approval&&!miniAlerts.size&&!voiceModeActive&&!$('modelPicker').open&&state==='idle'&&windowMode==='mini_expanded')requestWindow('mini');}
function updateMiniApproval(){const blocked=miniChosen&&(!windowReady||windowMode!=='mini_expanded');for(const id of ['approvalAllow','approvalTurn','approvalAlways'])if($(id))$(id).disabled=blocked;}
function renderMiniAlerts(){const root=$('miniAlerts');root.replaceChildren();for(const [key,text]of miniAlerts){const row=document.createElement('div');const p=document.createElement('p');p.textContent=text;const close=document.createElement('button');close.type='button';close.textContent='×';close.setAttribute('aria-label',t('common.close'));close.onclick=()=>{miniAlerts.delete(key);renderMiniAlerts();collapseMiniIfSafe()};row.append(p,close);root.append(row)}root.hidden=!miniAlerts.size;}
$('miniToggle').onclick=toggleMini;$('miniLatest').onclick=()=>{miniChosen=false;userSettings.miniMode='full';requestWindow('full')};$('miniTopmost').onchange=async()=>{userSettings.miniTopmost=$('miniTopmost').checked;try{await api('/api/settings',{miniTopmost:userSettings.miniTopmost});if(miniChosen)await requestWindow(windowMode)}catch{}};document.addEventListener('keydown',e=>{if(e.ctrlKey&&e.shiftKey&&e.code==='KeyM'&&!e.isComposing){e.preventDefault();if(!e.repeat)toggleMini()}});updateMiniText();

function renderEndpoints(){const root=$('endpointList');root.replaceChildren();$('endpointOnboarding').hidden=endpointItems.length>0;$('endpointOnboarding').textContent=t('endpoints.onboarding');if(!endpointItems.length){const p=document.createElement('p');p.className='setting-help';p.textContent=t('endpoints.empty');root.append(p)}for(const item of endpointItems){const row=document.createElement('div');row.className='endpoint-row';const label=document.createElement('strong');label.textContent=item.name;const detail=document.createElement('p');detail.className='setting-help';detail.textContent=(item.kind==='acp'?'ACP':'OpenAI')+' · '+(item.has_key?t('endpoints.hasKey'):t('endpoints.noKey'))+(item.locked?' · 🔒':'');const actions=document.createElement('div');actions.className='settings-actions';for(const action of ['edit','test','delete']){if(item.locked&&action!=='test')continue;const button=document.createElement('button');button.type='button';button.textContent=t('endpoints.'+action);button.onclick=async()=>{if(action==='edit'){editEndpoint(item);return}button.disabled=true;try{if(action==='delete'){await api('/api/endpoints/'+encodeURIComponent(item.id),undefined,{method:'DELETE'});await loadEndpoints();await loadModels()}else{$('endpointResult').textContent=t('endpoints.testing');const result=await api('/api/endpoints/'+encodeURIComponent(item.id)+'/test',{});$('endpointResult').textContent=result.ok?t('endpoints.testSuccess')+' · '+(result.models||[]).join(', ')+(Number.isFinite(result.max_model_len)?' · '+result.max_model_len+' tokens':'')+(Number.isFinite(result.latency_ms)?' · '+result.latency_ms+' ms':''):t(result.error?.message_key||'endpoints.testFailed')}}catch{$('endpointResult').textContent=t('endpoints.testFailed')}finally{button.disabled=false}};actions.append(button)}row.append(label,detail,actions);root.append(row)}}
async function loadEndpoints(){try{const data=demo?{endpoints:endpointItems}:await api('/api/endpoints');endpointItems=Array.isArray(data.endpoints)?data.endpoints:[];renderEndpoints()}catch{$('endpointResult').textContent=t('endpoints.testFailed')}}
function editEndpoint(item=null){endpointEditing=item?.id||null;$('endpointEditor').hidden=false;for(const [id,field]of [['endpointName','name'],['endpointUrl','base_url'],['endpointCommand','command'],['endpointModel','model']])$(id).value=item?.[field]||'';$('endpointKind').value=item?.kind||'openai';$('endpointArgs').value=(item?.args||[]).join(String.fromCharCode(10));$('endpointVision').checked=item?.vision===true;$('endpointEnabled').checked=item?.enabled!==false;$('endpointKey').value='';$('endpointKey').dataset.dirty='false';$('endpointResult').textContent='';updateEndpointKind();$('endpointName').focus();}
function updateEndpointKind(){const acp=$('endpointKind').value==='acp';$('endpointOpenAIFields').hidden=acp;$('endpointACPFields').hidden=!acp;}
$('addEndpoint').onclick=()=>editEndpoint();$('cancelEndpoint').onclick=()=>{$('endpointKey').value='';$('endpointEditor').hidden=true};$('endpointKind').onchange=updateEndpointKind;$('endpointKey').oninput=()=>{$('endpointKey').dataset.dirty='true'};$('saveEndpoint').onclick=async()=>{const kind=$('endpointKind').value,name=$('endpointName').value.trim();if(!name)return;const data={name,kind,model:$('endpointModel').value.trim()||null,vision:$('endpointVision').checked,enabled:$('endpointEnabled').checked};if(kind==='openai'){try{const url=new URL($('endpointUrl').value.trim());if(!['http:','https:'].includes(url.protocol)||url.username||url.password)throw Error();data.base_url=url.href}catch{$('endpointResult').textContent=t('endpoints.urlHint');return}}else{data.command=$('endpointCommand').value.trim();if(!data.command)return;data.args=$('endpointArgs').value.split(/\r?\n/).filter(x=>x.trim());}if($('endpointKey').dataset.dirty==='true')data.api_key=$('endpointKey').value;$('saveEndpoint').disabled=true;try{await api(endpointEditing?'/api/endpoints/'+encodeURIComponent(endpointEditing):'/api/endpoints',data,endpointEditing?{method:'PATCH'}:{});$('endpointKey').value='';$('endpointKey').dataset.dirty='false';$('endpointEditor').hidden=true;await loadEndpoints();await loadModels()}catch{$('endpointResult').textContent=t('endpoints.testFailed')}finally{$('saveEndpoint').disabled=false;delete data.api_key}};$('endpointOnboarding').onclick=()=>{refreshSettingsPanel();loadEndpoints();$('prefs').showModal();$('endpointSettings').scrollIntoView({block:'start'})};if(!demo)loadEndpoints();

function accountTime(value){return Number.isFinite(value)?window.DokkaebiI18n.formatTime(new Date(value*1000),{hour:'2-digit',minute:'2-digit'}):'—'}
function renderAccounts(snapshot=accountSnapshot){accountSnapshot={...accountSnapshot,...snapshot};$('accountStrategy').value=accountSnapshot.strategy||'stay';$('accountThreshold').value=Math.round((accountSnapshot.switch_threshold??0.9)*100);$('accountThresholdValue').textContent=$('accountThreshold').value+'%';for(const option of $('accountStrategy').options)option.textContent=t('accounts.strategy.'+(option.value==='expiring-first'?'expiringFirst':option.value));const root=$('accountList');root.replaceChildren();const all=Array.isArray(accountSnapshot.accounts)?accountSnapshot.accounts:[];if(!all.length){const p=document.createElement('p');p.className='setting-help';p.textContent=t('accounts.empty');root.append(p)}for(const provider of ['claude','codex']){const items=all.filter(a=>a.provider===provider).sort((a,b)=>(a.priority||0)-(b.priority||0));if(!items.length)continue;const heading=document.createElement('h4');heading.textContent=provider==='claude'?'Claude':'Codex';root.append(heading);items.forEach((item,index)=>{const row=document.createElement('div');row.className='account-row';const name=document.createElement('input');name.value=item.label||'';name.setAttribute('aria-label',t('accounts.label'));const plan=document.createElement('input');plan.value=item.plan||'';plan.placeholder=t('accounts.plan');plan.setAttribute('aria-label',t('accounts.plan'));const save=document.createElement('button');save.type='button';save.textContent=t('settings.save');save.onclick=async()=>{save.disabled=true;try{await api('/api/accounts/'+encodeURIComponent(item.id),{label:name.value.trim(),plan:plan.value.trim()},{method:'PATCH'});await loadAccounts()}catch{save.disabled=false}};const status=document.createElement('p');status.className='account-status';const limited=(item.retry_at||0)>Date.now()/1000||Object.values(item.windows||{}).some(w=>Number(w.used_percent)>=100);status.textContent=!item.enabled?t('accounts.status.disabled'):item.needs_login?t('accounts.status.needsLogin'):limited?t('accounts.status.limited',{time:accountTime(item.retry_at)}):t('accounts.status.ready');row.append(name,plan,save,status);for(const [period,key]of [['5h','usage5h'],['7d','usage7d']]){const data=item.windows?.[period];const wrap=document.createElement('div');wrap.className='account-usage';const label=document.createElement('span');const used=Number.isFinite(data?.used_percent)?Math.min(100,Math.max(0,data.used_percent)):null;label.textContent=t('accounts.'+key)+' · '+(used===null?'—':used+'%');const bar=document.createElement('progress');bar.max=100;bar.value=used??0;bar.setAttribute('aria-label',label.textContent);const reset=document.createElement('small');reset.textContent=t('accounts.resetsAt',{time:accountTime(data?.reset_at)});wrap.append(label,bar,reset);row.append(wrap)}const controls=document.createElement('div');controls.className='settings-actions';const toggle=document.createElement('input');toggle.type='checkbox';toggle.checked=item.enabled===true;toggle.setAttribute('aria-label',t('accounts.enabled')+' · '+item.label);toggle.onchange=async()=>{toggle.disabled=true;try{await api('/api/accounts/'+encodeURIComponent(item.id),{enabled:toggle.checked},{method:'PATCH'});await loadAccounts()}catch{toggle.checked=item.enabled===true;toggle.disabled=false}};controls.append(toggle);for(const [action,delta]of [['up',-1],['down',1]]){const button=document.createElement('button');button.type='button';button.textContent=delta<0?'↑':'↓';button.setAttribute('aria-label',t('accounts.'+action));button.disabled=index+delta<0||index+delta>=items.length;button.onclick=async()=>{button.disabled=true;const ids=items.map(x=>x.id);[ids[index],ids[index+delta]]=[ids[index+delta],ids[index]];try{await api('/api/accounts/reorder',{provider,ids});await loadAccounts()}catch{button.disabled=false}};controls.append(button)}const login=document.createElement('button');login.type='button';login.textContent=t('accounts.login');const command=document.createElement('textarea');command.className='account-login-command';command.readOnly=true;command.hidden=true;command.setAttribute('aria-label',t('accounts.loginHint'));const copy=document.createElement('button');copy.type='button';copy.hidden=true;copy.textContent=t('accounts.copy');copy.onclick=async()=>{try{await navigator.clipboard.writeText(command.value)}catch{command.focus();command.select()}};login.onclick=async()=>{login.disabled=true;try{const result=await api('/api/accounts/'+encodeURIComponent(item.id)+'/login',{});command.value=String(result.command||'');command.hidden=false;copy.hidden=false;command.focus();command.select()}catch{}finally{login.disabled=false}};const remove=document.createElement('button');remove.type='button';remove.textContent=t('accounts.delete');remove.onclick=async()=>{remove.disabled=true;try{await api('/api/accounts/'+encodeURIComponent(item.id),undefined,{method:'DELETE'});await loadAccounts()}catch{remove.disabled=false}};controls.append(login,copy,remove);row.append(controls,command);root.append(row)})}}
async function loadAccounts(){try{renderAccounts(demo?accountSnapshot:await api('/api/accounts'))}catch{$('accountFeedback').textContent=t('error.request')}}
$('accountThreshold').oninput=()=>{$('accountThresholdValue').textContent=$('accountThreshold').value+'%'};$('saveAccountConfig').onclick=async()=>{try{await api('/api/accounts/config',{strategy:$('accountStrategy').value,switch_threshold:Number($('accountThreshold').value)/100});await loadAccounts()}catch{}};$('addAccount').onclick=async()=>{const provider=$('newAccountProvider').value,label=$('newAccountLabel').value.trim(),config_dir=$('newAccountFolder').value.trim();if(!label||!(/^[A-Za-z]:[\\/]/.test(config_dir)||config_dir.startsWith('/'))){$('accountFeedback').textContent=t('accounts.configDirHint');return}$('addAccount').disabled=true;try{await api('/api/accounts',{provider,label,config_dir,enabled:true});$('newAccountLabel').value='';$('newAccountFolder').value='';await loadAccounts()}catch{$('accountFeedback').textContent=t('error.request')}finally{$('addAccount').disabled=false}};

$('modelPicker').addEventListener('toggle',()=>{if(!miniChosen)return;if($('modelPicker').open)expandMini('model');else collapseMiniIfSafe()});

function appendVerification(row,id){row.querySelector('.verification')?.remove();const d=verificationRecords.get(id);if(!d)return;const root=document.createElement('span');root.className='verification';const labels=(Array.isArray(d.changed)?d.changed:[]).filter(x=>typeof x==='string').map(x=>capTool(x,80)).slice(0,8).join(' · ');if(d.ok===true){const mark=document.createElement('span');mark.className='verify-ok';mark.textContent='✓';mark.title=t('verify.ok')+' · '+Object.entries(d.phases||{[d.phase]:d.ms}).map(([phase,ms])=>phase+(Number.isFinite(ms)?' '+ms+' ms':'')).join(' · ');mark.setAttribute('aria-label',t('verify.ok'));root.append(mark)}if(labels){const changed=document.createElement('span');changed.className='verify-changed';changed.textContent=t(d.ok===false?'verify.drift':'verify.changed',{labels});root.append(changed)}row.append(root);compactActivity();}
function renderVerification(d){if(!['pre','chunk','post','checkpoint','final'].includes(d.phase))return;const standalone=d.phase==='checkpoint'||d.phase==='final';const id=standalone?'verify:'+String(d.turn??'')+':'+d.phase:d.tool_call_id;if(!id)return;const previous=verificationRecords.get(id);verificationRecords.set(id,{...d,phases:{...(previous?.phases||{}),[d.phase]:d.ms},changed:[...new Set([...(previous?.changed||[]),...(d.changed||[])])]});if(standalone){let row=activityRows.get(id);if(!row){row=document.createElement('div');row.className='event verify-standalone';activityRows.set(id,row);$('activity').prepend(row)}row.textContent=d.phase==='final'?t('verify.final'):'CHECKPOINT';appendVerification(row,id)}else{const row=activityRows.get(id);if(row)appendVerification(row,id)}}

function compactActivity(){const list=$('activity'),panel=list.closest('.activity');if(!panel)return;const available=panel.clientHeight-parseFloat(getComputedStyle(panel).paddingTop)-parseFloat(getComputedStyle(panel).paddingBottom)-panel.querySelector('h2').getBoundingClientRect().height-parseFloat(getComputedStyle(panel.querySelector('h2')).marginBottom);list.style.height=Math.max(13,Math.floor(available/13)*13)+'px';list.scrollTop=0;}new ResizeObserver(compactActivity).observe($('activity').closest('.activity'));

// Voice observations contain only event name, UTF-16 character count and epoch milliseconds.
function voiceObservation(type,length){const entry=Object.freeze({type,length,ts:Date.now()});const ledger=window.__dokkaebiVoiceLedger||(window.__dokkaebiVoiceLedger=[]);ledger.push(entry);if(ledger.length>100)ledger.splice(0,ledger.length-100);window.dispatchEvent(new CustomEvent('dokkaebi:voice-observation',{detail:entry}));}
function handleDictationResult(e){if(cancelled)return;const results=Array.from(e.results);$('voiceTranscript').textContent=results.map(r=>r[0].transcript).join(' ');if(!results.some(r=>r.isFinal))return;$('input').value=results.filter(r=>r.isFinal).map(r=>r[0].transcript).join(' ');voiceObservation('dictation_final',$('input').value.length);recognition?.stop();stopMeter();event('status',{status:'idle'});if(userSettings.autoVoiceSend)return send('voice');}
// TEST ONLY: ?voiceTest=1 exposes injection through the same final-result handler.
// No microphone is started. The normal autoVoiceSend policy and chat API still apply.
function installVoiceTestSeam(){if(new URLSearchParams(location.search).get('voiceTest')!=='1')return;window.__dokkaebiVoiceTest=Object.freeze({injectResult(text,isFinal=true){if(typeof text!=='string'||typeof isFinal!=='boolean')throw new TypeError('Invalid recognition result');cancelled=false;const result=[{transcript:text}];result.isFinal=isFinal;return handleDictationResult({results:[result]});}});}
installVoiceTestSeam();

function renderVisionModels(rows){const select=$('visionModel');select.replaceChildren();const auto=document.createElement('option');auto.value='auto';auto.textContent=t('settings.visionModel.auto');select.append(auto);for(const row of rows){if(row.vision!==true||row.enabled===false)continue;const option=document.createElement('option');option.value=row.id;option.textContent=row.label||row.name||row.id;option.disabled=row.available===false;option.title=row.reason||'';select.append(option)}if(!Array.from(select.options).some(o=>o.value===userSettings.vision_model)){const missing=document.createElement('option');missing.value=userSettings.vision_model;missing.textContent=t('settings.visionModel.unavailable');missing.disabled=true;select.append(missing)}select.value=userSettings.vision_model;}
async function loadVisionModels(){try{const data=await api('/api/models');renderVisionModels(data.models||[])}catch{$('visionModelFeedback').textContent=t('settings.visionModel.unavailable')}}
async function changeVisionModel(){const select=$('visionModel'),value=select.value;select.disabled=true;try{await api('/api/settings',{vision_model:value});userSettings.vision_model=value;$('visionModelFeedback').textContent=t('settings.saved')}catch{select.value=userSettings.vision_model;$('visionModelFeedback').textContent=t('settings.visionModel.unavailable')}finally{select.disabled=false}}
$('visionModel').onchange=changeVisionModel;
