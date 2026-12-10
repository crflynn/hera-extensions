# Changelog

## [2.0.0](https://github.com/crflynn/hera-extensions/compare/v1.1.0...v2.0.0) (2026-12-10)


### ⚠ BREAKING CHANGES

* Parameterized `TemplateTag` attributes are no longer strings or enum members and do not appear in enum iteration. Continue calling `.format(...)` before passing them to Hera. Fixed tags remain string enum members.

### Features

* **local-runner:** accept template and cron definitions directly ([#35](https://github.com/crflynn/hera-extensions/issues/35)) ([36b7861](https://github.com/crflynn/hera-extensions/commit/36b78616bbd1637b5259a5ff2b786482611e2268))
* **local-runner:** forward named outputs from nested graphs ([#27](https://github.com/crflynn/hera-extensions/issues/27)) ([b44be5c](https://github.com/crflynn/hera-extensions/commit/b44be5cea3c23df4877a066e07edfd363c0e8ff7))
* **local-runner:** ignore lifecycle hooks by default ([#37](https://github.com/crflynn/hera-extensions/issues/37)) ([580ea11](https://github.com/crflynn/hera-extensions/commit/580ea113bfad0b8d1fde054225187ead0f824b5c))
* **local-runner:** support absolute Docker file artifact paths ([#28](https://github.com/crflynn/hera-extensions/issues/28)) ([c91eb97](https://github.com/crflynn/hera-extensions/commit/c91eb97cf98974a64a53a98e3da2d2156782e2fb))


### Bug Fixes

* correct workflow preflight, retries, and template rendering ([#33](https://github.com/crflynn/hera-extensions/issues/33)) ([10b4aba](https://github.com/crflynn/hera-extensions/commit/10b4abaefa623c0e16265508ec1216e7ce45cc0c))
* correct workflow validation, scheduling, and Helm rendering ([#29](https://github.com/crflynn/hera-extensions/issues/29)) ([c6e6c79](https://github.com/crflynn/hera-extensions/commit/c6e6c79a05c33d00fc37a1f6f8d8f92a6a15c688))
* **schedules:** validate intervals after nanosecond truncation ([#30](https://github.com/crflynn/hera-extensions/issues/30)) ([e08e6c5](https://github.com/crflynn/hera-extensions/commit/e08e6c50121f2e793abd963f0b8a519edc7fb649))
* **validation:** accept compact nested JSON parameters ([#25](https://github.com/crflynn/hera-extensions/issues/25)) ([ec75d5d](https://github.com/crflynn/hera-extensions/commit/ec75d5d7a5c3da8fb1b3dea339e8b9f60c66f29d))

## [1.1.0](https://github.com/crflynn/hera-extensions/compare/v1.0.0...v1.1.0) (2026-12-09)


### Features

* **local-runner:** add opt-in Docker execution ([#18](https://github.com/crflynn/hera-extensions/issues/18)) ([ba0c0fd](https://github.com/crflynn/hera-extensions/commit/ba0c0fde3fc2f040f6a479d9b9cdca4e3d3e96a3))
* **local-runner:** pass local files and directories as artifacts ([#16](https://github.com/crflynn/hera-extensions/issues/16)) ([878b46b](https://github.com/crflynn/hera-extensions/commit/878b46bf7b8a15c0aba2b4624b58e33d67520f53))
* **local-runner:** pass named Script output parameters ([#17](https://github.com/crflynn/hera-extensions/issues/17)) ([5621137](https://github.com/crflynn/hera-extensions/commit/56211377b92900261361c347dea886fbf6e90d70))


### Bug Fixes

* **release:** sync uv.lock during version bumps ([#23](https://github.com/crflynn/hera-extensions/issues/23)) ([7a7a02f](https://github.com/crflynn/hera-extensions/commit/7a7a02fca8f8ef0bda67f7695a6b5f3ecdb0b94a))
* **settings:** require actual CI check contexts ([#10](https://github.com/crflynn/hera-extensions/issues/10)) ([0816429](https://github.com/crflynn/hera-extensions/commit/081642981d1b7938ec1d7704e7a8989620e0be27))

## [1.0.0](https://github.com/crflynn/hera-extensions/compare/v0.1.0...v1.0.0) (2026-12-08)


### ⚠ BREAKING CHANGES

* **local-runner:** custom run_with_timeout implementations must accept fractional timeout seconds.
* **helm:** CronWorkflowTemplate now accepts CronWorkflow fields and derives its template reference from name. The nested cron_workflow field and expression to_helm() methods are removed.

### Features

* add phase 1 local runner skeleton ([6082141](https://github.com/crflynn/hera-extensions/commit/6082141acc32abcab3b2b99db139cd25091ea4d5))
* **helm:** add Helm-safe Argo expression rendering ([ceca471](https://github.com/crflynn/hera-extensions/commit/ceca471184f32dccd25f5d027b439161063b1f76))
* **local-runner:** combine DAG sequence formats and bounds ([3c0c442](https://github.com/crflynn/hera-extensions/commit/3c0c4429c182f65db3b5ef8eefde06d8c15f2bc7))
* **local-runner:** combine Steps sequence formats and bounds ([bb4c755](https://github.com/crflynn/hera-extensions/commit/bb4c7559cf00108340c1c07e9569d4e4cc98cc0d))
* **local-runner:** compare DAG input parameters in when ([bac2685](https://github.com/crflynn/hera-extensions/commit/bac2685b67c8f52335e0f29f30fc9a7d6e6edae0))
* **local-runner:** compare string parameters in expression tags ([b41782d](https://github.com/crflynn/hera-extensions/commit/b41782dbe00ec633c86fd9f2fd199dea3de11ae6))
* **local-runner:** depend on skipped and omitted tasks ([9ec6f74](https://github.com/crflynn/hera-extensions/commit/9ec6f74e7999272e649e09d922ca50e803173a98))
* **local-runner:** enforce script pendingTimeout ([208fd5d](https://github.com/crflynn/hera-extensions/commit/208fd5d3fc858a551ba5b0f0219dbe29c888339f))
* **local-runner:** enforce script template deadlines ([ea48161](https://github.com/crflynn/hera-extensions/commit/ea4816196d7d430e6eca27b9e3c7878a61b80a02))
* **local-runner:** expose Running status to Steps ([44e5ac4](https://github.com/crflynn/hera-extensions/commit/44e5ac426e5e1991fe9d16a0cf7b9da8b52c1f27))
* **local-runner:** expose workflow status to exit steps ([a40aa59](https://github.com/crflynn/hera-extensions/commit/a40aa593986c2e950ccad98a6124c0fd17e8ce58))
* **local-runner:** interpolate task status in arguments ([3027c83](https://github.com/crflynn/hera-extensions/commit/3027c83ba951b1c8bfd6a1f7a95f10d1d103e803))
* **local-runner:** interpolate workflow status arguments ([ab67e0e](https://github.com/crflynn/hera-extensions/commit/ab67e0ed3de52ce276f81216dc3164d527903f35))
* **local-runner:** interpolate workflow status in exit handlers ([b83e5f9](https://github.com/crflynn/hera-extensions/commit/b83e5f9bc823c66b6414bba18b9a0c4b0126502d))
* **local-runner:** interpolate workflow status in script sources ([62f9167](https://github.com/crflynn/hera-extensions/commit/62f916731f815977aa589380c7941b39e34cef2b))
* **local-runner:** map scalar object item fields ([b75999e](https://github.com/crflynn/hera-extensions/commit/b75999e1b47405b33d0fe64fde64f5fd3d0a6bac))
* **local-runner:** map static item fields to inputs ([a1c254f](https://github.com/crflynn/hera-extensions/commit/a1c254fce1d6e9a8ffcc0d6f61d7f72f52bed558))
* **local-runner:** mix DAG sequence sources ([2cae6fd](https://github.com/crflynn/hera-extensions/commit/2cae6fd345db91e435202b425cceffc12b14e040))
* **local-runner:** mix scalar and object items ([54529d4](https://github.com/crflynn/hera-extensions/commit/54529d46a9063f28b58f4eb4f627e59ea064ab37))
* **local-runner:** mix Steps sequence sources ([02d855f](https://github.com/crflynn/hera-extensions/commit/02d855fd5ab025c81f2c860c06c039ddf7222c98))
* **local-runner:** negate dependency status terms ([7f2e6b7](https://github.com/crflynn/hera-extensions/commit/7f2e6b7d008d3cba89aa111aa5b52452b1bdb124))
* **local-runner:** run supported onExit handlers ([29a5351](https://github.com/crflynn/hera-extensions/commit/29a5351a78041b35c8efa5069519003ed1a32b2f))
* **local-runner:** support boolean Steps fan-out ([b757a87](https://github.com/crflynn/hera-extensions/commit/b757a870d20871560a530292567793b8d8b66722))
* **local-runner:** support bounded dynamic DAG withParam ([83ef3d9](https://github.com/crflynn/hera-extensions/commit/83ef3d92c0099f080720ffe2a17ac7305c2e7c36))
* **local-runner:** support bounded retry backoff ([3b1f89f](https://github.com/crflynn/hera-extensions/commit/3b1f89f069f6bf53e3c7d7ac681949e50095556f))
* **local-runner:** support bounded retry policies ([c49222a](https://github.com/crflynn/hera-extensions/commit/c49222ad51c45e466cf533e758f11bb7e99f589b))
* **local-runner:** support bounded script retries ([e669342](https://github.com/crflynn/hera-extensions/commit/e669342a780fc0b09db1ca104ca348546caa6d44))
* **local-runner:** support conditional DAG semantics ([7d6b103](https://github.com/crflynn/hera-extensions/commit/7d6b1039d98d36fc2e39752cfe52e51b4bb4ad52))
* **local-runner:** support continueOn failure and error ([52a8df2](https://github.com/crflynn/hera-extensions/commit/52a8df271571e0614484eafb1a78463d25726188))
* **local-runner:** support DAG fan-out failure statuses ([a8b25a9](https://github.com/crflynn/hera-extensions/commit/a8b25a9c34bd1c35b9f6b3604808afbdb6dc8fcd))
* **local-runner:** support DAG fan-out status conditions ([d1aede4](https://github.com/crflynn/hera-extensions/commit/d1aede4218f94d4d77fadd59562108c746d93da7))
* **local-runner:** support DAG sequence formats from inputs ([05a8cb9](https://github.com/crflynn/hera-extensions/commit/05a8cb9d7721422014e5a5a51541ce12680997d6))
* **local-runner:** support DAG sequence formats from task results ([46d90af](https://github.com/crflynn/hera-extensions/commit/46d90af21c8c7b1cdb8d64f1e687da8b3dbcfb3c))
* **local-runner:** support DAG sequence formats from workflow parameters ([04c8f6e](https://github.com/crflynn/hera-extensions/commit/04c8f6ef5d43edcd1bb32e6c083d09d80953f0f1))
* **local-runner:** support DAG sequence parameter bounds ([6a28291](https://github.com/crflynn/hera-extensions/commit/6a282914448fe041c59164ac85c00d8fd480978a))
* **local-runner:** support DAG withParam inputs ([226677e](https://github.com/crflynn/hera-extensions/commit/226677e8c261a5ed3bd1daf910845f1965095f27))
* **local-runner:** support direct expression references ([3e40fac](https://github.com/crflynn/hera-extensions/commit/3e40facec7c193b579a39b0fed279739e11eb3c0))
* **local-runner:** support dynamic DAG withSequence bounds ([531c74a](https://github.com/crflynn/hera-extensions/commit/531c74a61aa6577a8dc4ef6a2f7b4eb61e620551))
* **local-runner:** support dynamic DAG withSequence counts ([a8dc7d2](https://github.com/crflynn/hera-extensions/commit/a8dc7d2de2b7ad1128674a025619e7a21e62e9a5))
* **local-runner:** support dynamic fan-out when conditions ([f03dd94](https://github.com/crflynn/hera-extensions/commit/f03dd940bb2b3ea37d7cbce8a7454ed76e43b056))
* **local-runner:** support dynamic Steps sequence bounds ([f426b48](https://github.com/crflynn/hera-extensions/commit/f426b483e6d561583835fb90cdbab975baf3626c))
* **local-runner:** support dynamic Steps sequence counts ([33e3224](https://github.com/crflynn/hera-extensions/commit/33e3224c7499dc6022938ba7a80bcb083f507e4b))
* **local-runner:** support dynamic Steps withParam ([f976d22](https://github.com/crflynn/hera-extensions/commit/f976d22e426b4dfd3b90a0e8e418aafa152876c5))
* **local-runner:** support Errored dependency status ([f911320](https://github.com/crflynn/hera-extensions/commit/f911320a19a32f17e81a15cbdab64c4f8272650c))
* **local-runner:** support finite float fan-out ([a77ff3e](https://github.com/crflynn/hera-extensions/commit/a77ff3edebf8989231eb9a3a7431e073a5bc997f))
* **local-runner:** support inequality task conditions ([bc84f50](https://github.com/crflynn/hera-extensions/commit/bc84f507f8cdf556ec9d209a7dbcafec9c695f9e))
* **local-runner:** support integer Steps fan-out ([e984f56](https://github.com/crflynn/hera-extensions/commit/e984f5615822cb91e062d004c2f059ce37fd4284))
* **local-runner:** support item-based DAG when conditions ([ba1faf6](https://github.com/crflynn/hera-extensions/commit/ba1faf6c045f99f23aa4218ca5f63c4915025b62))
* **local-runner:** support literal Steps withParam arrays ([170b722](https://github.com/crflynn/hera-extensions/commit/170b72247075533dcc885c8bdd71e67bafc28775))
* **local-runner:** support mixed scalar fan-out ([b719de8](https://github.com/crflynn/hera-extensions/commit/b719de8ea0da47f9a4c5fce2c848f9fe26b72772))
* **local-runner:** support multi-bound parameter sequences ([bb00a9a](https://github.com/crflynn/hera-extensions/commit/bb00a9a562cfdf645315ed6ffbe724b08bff8217))
* **local-runner:** support multi-bound Steps sequences ([469a771](https://github.com/crflynn/hera-extensions/commit/469a7712ccf5d74d8ad6b9051a963d19a112ef6f))
* **local-runner:** support multiple DAG sequence bounds ([bf6506f](https://github.com/crflynn/hera-extensions/commit/bf6506fa9adc5c3de57e7696bd7b348cbac897d5))
* **local-runner:** support object Steps fan-out ([c9238be](https://github.com/crflynn/hera-extensions/commit/c9238be6bdf50743463b9c31efaaeb2ff91724a5))
* **local-runner:** support parameter-based Steps withParam ([025c1dd](https://github.com/crflynn/hera-extensions/commit/025c1dd4db1157288deaac9ec5eae01a9b54f5a3))
* **local-runner:** support programmatic cancellation ([77a58c7](https://github.com/crflynn/hera-extensions/commit/77a58c718a434e5017ac7ee449b602c56dac801b))
* **local-runner:** support quoted parameter conditions ([6e47dac](https://github.com/crflynn/hera-extensions/commit/6e47dac90897d4fb6258ee7a2c1094a1df311c9f))
* **local-runner:** support script template timeouts ([98fdad8](https://github.com/crflynn/hera-extensions/commit/98fdad858ad311098473f371724eae652a7c73b2))
* **local-runner:** support skipped fanout dependencies ([cbf2fb3](https://github.com/crflynn/hera-extensions/commit/cbf2fb3e4b7df49afa45d2dfc96d567d41d236c5))
* **local-runner:** support static DAG withItems fan-out ([3e4ec32](https://github.com/crflynn/hera-extensions/commit/3e4ec324e854fcf2dfa7c929af6d9377d7705b75))
* **local-runner:** support static DAG withParam fan-out ([396ec85](https://github.com/crflynn/hera-extensions/commit/396ec855742e434dd1b95f9a5054bd11d89622ac))
* **local-runner:** support static DAG withSequence fan-out ([d8d33a1](https://github.com/crflynn/hera-extensions/commit/d8d33a1c6fb6072fc2666c3fcc1041fb1aca2b0e))
* **local-runner:** support static sequence fan-out ([8a316da](https://github.com/crflynn/hera-extensions/commit/8a316da6cd7d3059c42d5cdd6d5f30de7a777e0b))
* **local-runner:** support static sequence formats ([2b3f8c3](https://github.com/crflynn/hera-extensions/commit/2b3f8c36edff5209c5e3c66075d22e156fdfce63))
* **local-runner:** support static Steps fan-out ([817427e](https://github.com/crflynn/hera-extensions/commit/817427e6ec473ee43ba34097aef4115138eb7490))
* **local-runner:** support status references in expressions ([308e96a](https://github.com/crflynn/hera-extensions/commit/308e96af381ee30be8fd40dcfed917f4aeb92a4c))
* **local-runner:** support Steps sequence formats from inputs ([c7c2fdb](https://github.com/crflynn/hera-extensions/commit/c7c2fdb0d3750f7383efa28dcad08b50d18cd2ac))
* **local-runner:** support Steps sequence formats from step results ([22929da](https://github.com/crflynn/hera-extensions/commit/22929da50d41807e0796e357062999031f71953f))
* **local-runner:** support Steps sequence formats from workflow parameters ([187cdc7](https://github.com/crflynn/hera-extensions/commit/187cdc72b651cb12f956bcfca61955c5bbb6d909))
* **local-runner:** support Steps sequence input bounds ([88d8e77](https://github.com/crflynn/hera-extensions/commit/88d8e77a69987d87ccb5f2a047e3b3f0a60616e7))
* **local-runner:** support Steps sequence parameter bounds ([1d5d79f](https://github.com/crflynn/hera-extensions/commit/1d5d79fbb5cc150620c00df5316e9b3153831fe9))
* **local-runner:** support Steps when conditions ([dd6d82d](https://github.com/crflynn/hera-extensions/commit/dd6d82d787922b4ad627754bf10b2989464a74a0))
* **local-runner:** support Steps withParam input arrays ([919c08b](https://github.com/crflynn/hera-extensions/commit/919c08b86ba2320f07e3d21e2569f7a1a036ed39))
* **local-runner:** support task status conditions ([b39d1f1](https://github.com/crflynn/hera-extensions/commit/b39d1f198fa32d68ff34f211e8976ddf788b43d6))
* **local-runner:** support two DAG sequence parameter bounds ([5018c5b](https://github.com/crflynn/hera-extensions/commit/5018c5bfcca4d6602f79cd7e12fbe0966f696947))
* **local-runner:** support workflow deadlines ([cf2e898](https://github.com/crflynn/hera-extensions/commit/cf2e898c6755312ab33b3bc53d5f074e4ebbdbe4))
* **local-runner:** support workflow parameter conditions ([a6bd515](https://github.com/crflynn/hera-extensions/commit/a6bd515effe6696124fda6f11bb6f06ba1ef9a79))
* **local-runner:** support workflow status in DAG handlers ([1c0b4c8](https://github.com/crflynn/hera-extensions/commit/1c0b4c89580768da1612583010005c68c3bea406))
* run DAG and Steps templates called from DAG and Steps templates ([22345a7](https://github.com/crflynn/hera-extensions/commit/22345a799c7a6cee03d7ae97239339d2e3a832b2))
* run Hera runner-constructor scripts ([bcd57f0](https://github.com/crflynn/hera-extensions/commit/bcd57f007c92005bde71752da57918523e97f246))
* **schedules:** add validated cron schedules ([5881c1b](https://github.com/crflynn/hera-extensions/commit/5881c1b817b80e835ac669066456484fd2df23cd))
* **settings:** require approval for main branch ([#9](https://github.com/crflynn/hera-extensions/issues/9)) ([72b3348](https://github.com/crflynn/hera-extensions/commit/72b33483a54d39a28fb2ca910ff0ff8b390fa2ba))
* **template-tags:** add strict Argo tag catalog ([fcfc0df](https://github.com/crflynn/hera-extensions/commit/fcfc0df3a7a584c17b3b307ee525cafc1594940a))
* **validation:** add Kubernetes metadata checks ([c2d4ea8](https://github.com/crflynn/hera-extensions/commit/c2d4ea8eb15b16aee55023f56710fa1cb7ab1f68))


### Bug Fixes

* **ci:** resolve runner formatting and type errors ([3b41241](https://github.com/crflynn/hera-extensions/commit/3b41241cb282020742ce408fd9b12b297959ff6b))
* keep only the last 256 kB of a task result, as Argo does ([16ed41a](https://github.com/crflynn/hera-extensions/commit/16ed41a4c0f82202ece6142b12bd3f1ea4cb3c13))
* **local-runner:** bound subprocess tree cleanup ([c8ec20b](https://github.com/crflynn/hera-extensions/commit/c8ec20bf7bd565f4cd51f7be6c219c2a826bfb38))
* **local-runner:** harden execution and split runner internals ([cc92597](https://github.com/crflynn/hera-extensions/commit/cc92597bfdc91f3925e492494a625500694b0de9))
* **local-runner:** interrupt retry waits on cancellation ([c6ca807](https://github.com/crflynn/hera-extensions/commit/c6ca807c0af2c2f91090ce24dfcd750797afb8ac))
* **local-runner:** preserve Error workflow status ([ab628b4](https://github.com/crflynn/hera-extensions/commit/ab628b409cdc3da23a6512370203ceeff5971f1b))
* **local-runner:** remove obsolete dependency tokenizer ([d78425c](https://github.com/crflynn/hera-extensions/commit/d78425c66ebdebadd7d98690f3ea50d15765f4d1))
* **local-runner:** start pending timeout at executor queue ([#7](https://github.com/crflynn/hera-extensions/issues/7)) ([0677aad](https://github.com/crflynn/hera-extensions/commit/0677aad2a5fc5908016a2e41a7aedabe0c341aec))
* **local-runner:** stop retries after cancellation ([ae80068](https://github.com/crflynn/hera-extensions/commit/ae800681ffb4575feb83296696c71708ab22d226))
* **renovate:** use pep621 manager ([#3](https://github.com/crflynn/hera-extensions/issues/3)) ([80ef456](https://github.com/crflynn/hera-extensions/commit/80ef456462167bb319ec6e7b8dffeecc80a86b5f)), closes [#2](https://github.com/crflynn/hera-extensions/issues/2)
* **settings:** remove release environment ([#6](https://github.com/crflynn/hera-extensions/issues/6)) ([187198f](https://github.com/crflynn/hera-extensions/commit/187198f04eca9bf65a8c8489d5821193f464c0e4))
* **spec:** accept the template-level failFast that Hera writes ([bb1a6a9](https://github.com/crflynn/hera-extensions/commit/bb1a6a93879b4a870dc49c01ab728872bbad08c9))


### Performance Improvements

* **local-runner:** scan pending timeouts once per scope ([838b35b](https://github.com/crflynn/hera-extensions/commit/838b35bd678d3e54066438c9764deef28cc80d72))


### Code Refactoring

* **helm:** derive templates from CronWorkflows ([b50e9e9](https://github.com/crflynn/hera-extensions/commit/b50e9e962b4c99622792a059ccf3d2e6b9908453))
