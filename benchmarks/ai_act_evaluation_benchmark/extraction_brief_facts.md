# Facts to answer for each AI system

Answer every fact. Fact ids, types and allowed values are below.

## infers_outputs (bool)
Does it infer from its inputs how to generate outputs such as predictions, content, recommendations or decisions, rather than only following rules written by people?

## operates_with_autonomy (bool)
Is it designed to operate with some level of autonomy, without a person directing each output?

## exclusive_military_defence_use (bool)
Is it placed on the market, put into service or used exclusively for military, defence or national security purposes?

## sole_purpose_scientific_research (bool)
Is it developed and put into service for the sole purpose of scientific research and development?

## purely_personal_use (bool)
Is the deployer a natural person using it in a purely personal, non-professional activity?

## processes_personal_data (bool)
Does it process personal data?

## evaluates_people (bool)
Does it evaluate, score, rank, classify or make predictions about individual people?

## performs_profiling (bool)
Does it profile people, meaning it uses personal data to evaluate personal aspects such as work performance, economic situation, health, preferences, interests, reliability, behaviour, location or movements?

## may_manipulate_behaviour (bool)
Could it use subliminal, purposefully manipulative or deceptive techniques, including playing on people's emotions, to change what they decide or do?

## targets_vulnerable_groups (bool)
Does it target or exploit vulnerabilities of people due to their age, disability or a specific social or economic situation?

## social_scoring (bool)
Does it evaluate or classify people over time based on their social behaviour or personal characteristics, with the resulting score used to treat them?

## predicts_crime_from_profiling_only (bool)
Does it assess or predict the risk of a person committing a criminal offence based solely on profiling or on personality traits?

## builds_face_database_by_untargeted_scraping (bool)
Does it create or expand facial recognition databases through untargeted scraping of facial images from the internet or CCTV footage?

## uses_biometric_data (bool)
Does it process biometric data, such as facial images, voice, gait or fingerprints?

## emotion_recognition (bool)
Does it identify or infer people's emotions or intentions?

## emotion_recognition_at_work_or_school (bool)
Does it infer the emotions of people at a workplace or in an education institution, including staff and students?

## medical_or_safety_reason (bool)
Is the emotion recognition put in place for medical or safety reasons?

## biometric_categorisation (bool)
Does it sort people into categories based on their biometric data?

## biometric_categorisation_prohibited_traits (bool)
Does that categorisation deduce or infer race, political opinions, trade union membership, religious or philosophical beliefs, sex life or sexual orientation?

## realtime_remote_biometric_id_for_policing (bool)
Is it used for real-time remote biometric identification in publicly accessible spaces for law enforcement?

## rbi_exception_claimed (bool)
Does the deployer rely on one of the narrow exceptions (targeted search for victims, an imminent threat, locating suspects of serious crimes) with prior authorisation?

## generates_synthetic_content (bool)
Does it generate or manipulate image, audio, video or text content?

## can_generate_intimate_imagery_or_csam (bool)
Can it generate or manipulate realistic intimate images, video or audio of an identifiable person, or child sexual abuse material?

## intimate_or_csam_intended_purpose (bool)
Is generating that material an intended purpose of the system?

## intimate_or_csam_foreseeable (bool)
Is generating it a reasonably foreseeable, reproducible outcome without significant modification?

## abuse_safeguards (list)
Which safeguards are in place to prevent that output and correct misuse?
- `refusal_training`: refusal training
- `output_filters`: output filters
- `abuse_detection`: abuse detection
- `notice_and_action`: notice and action

## deployer_uses_for_intimate_or_csam (bool)
Does the deployer use it to generate that material?

## annex_i_product (enum)
Is it a product, or a component of a product, covered by the EU product-safety laws listed in Annex I, and under which section?
- `none`: not an Annex I product
- `section_a`: Annex I Section A product
- `section_b`: Annex I Section B product

## ai_is_the_product (bool)
Is the AI system itself the regulated product, rather than a component of it?

## third_party_assessment_for_health_safety (bool)
Does the product need a third-party conformity assessment for health and safety risks under that law?

## provider_states_safety_purpose (bool)
Is the provider's stated intended purpose to prevent or mitigate risks to the health and safety of persons or property?

## annex_iii_points (list)
Which Annex III uses does the intended purpose match? Leave the list empty if none.
- `1a`: 1(a) remote biometric identification, not identity verification
- `1b`: 1(b) biometric categorisation by sensitive or protected traits
- `1c`: 1(c) emotion recognition
- `2`: 2 safety component in critical infrastructure
- `3a`: 3(a) education: admission or placement
- `3b`: 3(b) education: evaluating learning outcomes
- `3c`: 3(c) education: level of education a person can access
- `3d`: 3(d) education: monitoring behaviour during tests
- `4a`: 4(a) employment: recruitment and selection
- `4b`: 4(b) employment: terms, promotion, termination, task allocation or monitoring
- `5a`: 5(a) eligibility for essential public benefits and services
- `5b`: 5(b) creditworthiness and credit scoring, except fraud detection
- `5c`: 5(c) life and health insurance risk and pricing
- `5d`: 5(d) emergency calls, dispatch and triage
- `6a`: 6(a) law enforcement: risk of becoming a victim
- `6b`: 6(b) law enforcement: polygraphs and similar tools
- `6c`: 6(c) law enforcement: reliability of evidence
- `6d`: 6(d) law enforcement: risk of offending or re-offending
- `6e`: 6(e) law enforcement: profiling in investigations
- `7a`: 7(a) migration: polygraphs and similar tools
- `7b`: 7(b) migration: security, irregular migration or health risk
- `7c`: 7(c) migration: asylum, visa and residence applications
- `7d`: 7(d) migration: detecting or identifying people, except travel document checks
- `8a`: 8(a) justice: assisting judicial authorities
- `8b`: 8(b) democracy: influencing elections or voting behaviour

## art6_3_condition (enum)
Does the provider claim the Art. 6(3) exemption, and on which ground?
- `none`: no exemption claimed
- `narrow_procedural_task`: a narrow procedural task
- `improves_prior_human_work`: improving the result of a completed human activity
- `detects_patterns_without_replacing_judgement`: detecting decision patterns without replacing or influencing the human assessment
- `preparatory_task`: a preparatory task to an assessment

## art6_3_assessment (text)
Where is the provider's documented Art. 6(3) assessment (document and location)?

## placed_on_market_on (date)
When was the system first placed on the EU market or put into service (or when will it be)?

## deployer_puts_own_name_or_trademark (bool)
Does the buyer put its own name or trademark on the system?

## deployer_substantially_modifies (bool)
Does the buyer make a substantial modification to the system?

## deployer_changes_intended_purpose (bool)
Does the buyer use it for a purpose the provider did not intend, in a way that makes it high risk?

## interacts_directly_with_people (bool)
Is it intended to interact directly with people, for example as a chatbot or voice assistant?

## produces_deepfakes (bool)
Does the deployer use it to generate or manipulate image, audio or video content that is a deep fake?

## publishes_ai_text_on_public_interest (bool)
Does the deployer publish AI-generated text to inform the public on matters of public interest without human review or editorial responsibility?

## develops_gpai_model (bool)
Does the vendor develop a general-purpose AI model and place it on the market?

## substantially_modifies_gpai_model (bool)
Does the vendor substantially modify a general-purpose AI model, for example by large-scale fine-tuning?

## gpai_systemic_risk (bool)
Is the model presumed or designated to have systemic risk, for example by training compute above 10^25 FLOPs or a Commission decision?

## security_function (bool)
Is it a security control, such as filtering phishing, malware or fraud?

## critical_infrastructure_operator (bool)
Is the deployer an operator of critical infrastructure, such as energy, transport, water or digital infrastructure?
