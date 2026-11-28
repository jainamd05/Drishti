# PROJECT: DRISHTI — VOICE-FIRST ADAPTIVE DIGITAL ENVIRONMENT

## 1. Project objective

Build a production-quality, functional, mobile-first application called Drishti.

Drishti is a multilingual, voice-first, intelligent digital environment that allows users to operate technology through natural conversations, execute everyday tasks, manage their digital lives, and dynamically personalize their interfaces.

The primary target users are elderly people, individuals with limited digital literacy, people with accessibility difficulties, and regional-language speakers across India. However, the application should be useful for everyone.

The core philosophy is:

"Humans should not have to adapt to technology. Technology should adapt to humans."

Do not build a conventional chatbot, static dashboard, or application containing only predefined voice commands. Build an extensible, context-aware, agentic application capable of understanding intentions and executing real actions.

## 2. Technology stack

Use the following recommended architecture:

- Mobile frontend: React Native, Expo development builds, and TypeScript.
- Backend: Python FastAPI.
- Local database: SQLite.
- Server database: SQLite for the prototype, with PostgreSQL compatibility for future expansion.
- AI engine: An LLM supporting structured outputs and tool calling.
- Voice engine: A configurable real-time multilingual speech-to-speech provider, or streaming speech-to-text and text-to-speech pipeline.
- State management: Zustand or an equivalent lightweight solution.
- Communication: WebSockets for real-time voice and action events, with REST APIs for conventional operations.
- Notifications: Native Android notification and scheduling integrations.
- Deployment: Docker for backend services.

Use documented, supported APIs and verify package compatibility before implementation.

Keep the architecture modular, maintainable, and extensible. Store API credentials securely in environment variables and never hardcode secrets into the frontend.

## 3. User interface and design

Create a premium, modern, minimal, accessible mobile interface.

The application should feel like an intelligent personal operating environment, not a chatbot.

Design requirements:

- Clean visual hierarchy and minimal clutter.
- Large, recognizable icons.
- Accessible typography and touch targets.
- Light and dark modes.
- Smooth but restrained animations.
- Regional-language labels throughout the application.
- High-contrast accessibility mode.
- Adjustable text and button sizes.
- Responsive layouts.
- Clear visual feedback for every action.
- Optional simplified interface for elderly users.

The default home screen should contain a personalized greeting, today's schedule, important reminders, frequently used contacts, pending tasks, quick actions, and essential notifications.

All dashboard components must be dynamically configurable.

Create functional screens for contacts, alarms, reminders, tasks, calendars, notes, notifications, personal memory, automation rules, application settings, accessibility, and connected services.

Avoid unnecessary navigation complexity.

## 4. Persistent floating voice controller

This is one of the most important features of the application.

Create a floating microphone button inspired by Wispr Flow that remains accessible across every application screen.

When inactive, display a compact microphone button near the bottom of the screen without obstructing important content.

When tapped, activate a continuous, real-time, two-way voice conversation similar to Gemini Live.

Expand the button into a compact floating voice controller containing:

- Live audio waveform.
- Listening and speaking indicators.
- Microphone mute and unmute controls.
- Stop conversation button.
- Processing and execution indicators.
- Optional expandable transcription.

Do not open a full-screen assistant, chatbot window, camera interface, or screen-sharing interface.

The existing application screen must remain visible and interactive throughout the conversation.

Users must be able to navigate, scroll, select items, open other screens within Drishti, and observe actions being executed while continuing to speak.

The voice session must persist across internal navigation.

Support natural pauses, conversational interruptions, follow-up instructions, corrections, and cancellation without requiring users to repeatedly press the microphone button.

Implement clear voice states: idle, connecting, listening, processing, speaking, executing, awaiting confirmation, error, and disconnected.

The waveform must reflect actual microphone activity rather than a decorative animation.

Microphone activation must always be visible and user-controlled.

## 5. Multilingual voice intelligence

Support Hindi, Marathi, Gujarati, and English.

Design the system so additional Indian languages can be integrated later.

The voice engine must understand:

- Regional accents.
- Indian English accents.
- Informal expressions.
- Mixed-language conversations.
- Natural speaking patterns.
- Incomplete sentences.
- Multiple intentions in one utterance.
- Context-dependent references.
- Contact names and regional pronunciations.
- Relative dates and times.
- Recurring schedules.

Automatically detect language where supported and respond in the user's preferred language.

Do not require users to manually switch languages every time they use words from another language.

Implement noise suppression, acoustic echo cancellation, voice activity detection, interruption handling, and recovery from interrupted connections.

When recognition is uncertain, ask only for the unclear portion rather than requiring the entire instruction to be repeated.

Never guess critical details such as phone numbers, contact identities, appointment dates, or reminder timings.

## 6. Context-aware intelligence

The assistant must understand what the user is currently viewing within Drishti.

Maintain a structured application context containing:

- Current screen.
- Selected item IDs.
- Visible components and their relevant data.
- Available actions.
- Current navigation state.
- Active dialogs.
- Recent conversation history.
- Relevant user preferences.

Allow users to naturally refer to visible objects using phrases such as "this contact", "these tasks", "that reminder", or "the second item".

The AI should resolve these references using actual application context rather than hallucinating information.

Update the context whenever the user navigates or changes their selection.

Do not rely on continuous screenshots when structured application context is sufficient.

## 7. Extensible agentic action execution engine

Build a centralized AI orchestration engine that converts natural-language intentions into executable actions.

The execution pipeline should be:

Voice input → Context understanding → Intent extraction → Task decomposition → Tool selection → Parameter validation → Permission checking → Clarification or confirmation → Execution → Result verification → Memory update → Visual and spoken feedback.

Do not use a large collection of hardcoded if-else statements matching specific sentences.

Create a structured tool registry.

Each tool should define its name, description, input schema, required parameters, permissions, risk level, execution handler, result schema, and undo capability where applicable.

The AI must be able to discover available tools, select appropriate tools, and combine multiple tools to accomplish a user's goal.

Support sequential and parallel execution where appropriate.

If an action fails, identify the failure, preserve successfully completed actions, and communicate the actual outcome.

Prevent duplicate actions caused by retries or repeated voice input using unique operation IDs and idempotency checks.

Never report an action as completed unless the execution handler confirms its success.

Design the tool registry so new capabilities can be added without redesigning the entire AI system.

## 8. Functional capabilities

Implement the following modules as working features.

### Contacts and communication

- Create, search, edit, and delete contacts.
- Save names using regional-language scripts.
- Store nicknames and personal relationships.
- Resolve relationship-based calling requests.
- Pin important contacts to the home screen.
- Open the native phone dialer.
- Prepare messages and launch supported messaging interfaces.
- Detect and resolve duplicate contacts.

### Alarms, reminders, and notifications

- Create, update, cancel, and snooze alarms and reminders.
- Support recurring schedules.
- Schedule local notifications that continue working when the application is closed, subject to platform permissions.
- Track reminder completion.
- Provide follow-up reminders for unfinished activities.
- Categorize notifications by user-defined importance.
- Provide spoken summaries of supported notifications.

Distinguish native system alarms from application-level scheduled reminders. Do not misrepresent one as the other.

### Intelligent task planning

- Create, edit, delete, prioritize, and complete tasks.
- Break complex goals into smaller tasks.
- Generate daily and weekly schedules.
- Identify scheduling conflicts.
- Support task dependencies and deadlines.
- Reschedule incomplete activities after user approval.
- Track recurring routines and progress.
- Generate daily briefings.

### Everyday assistance

- Create and organize notes.
- Maintain shopping lists.
- Record household expenses.
- Calculate totals and budgets.
- Search saved information.
- Provide translations and calculations.
- Retrieve weather information using a configured service.
- Explain user-selected documents and images through authorized integrations.
- Open supported external applications.

### Device and accessibility controls

- Modify Drishti's language, typography, appearance, navigation, and accessibility preferences.
- Open supported native device settings.
- Use platform-authorized APIs for supported device operations.
- Never bypass Android permissions or operating system restrictions.

The architecture must allow additional tools and external service integrations to be introduced later.

## 9. Dynamic adaptive UI engine

The application's interface must not be a permanently fixed collection of screens.

Build a dynamic rendering engine that generates and updates interfaces using structured JSON schemas.

Create a reusable component registry containing cards, buttons, contact tiles, task lists, calendar views, reminder panels, charts, notes, notification panels, navigation items, and quick actions.

The AI should be able to modify:

- Component visibility.
- Component order.
- Layout and grouping.
- Text size and color.
- Button size.
- Interface language.
- Navigation complexity.
- Data filtering and sorting.
- Conditional display rules.
- Frequently used actions.
- Home screen organization.

For example, a user requesting only important contacts, reminders, and today's tasks should receive a genuinely reconstructed dashboard, not merely a textual explanation.

Generate validated component schemas rather than arbitrary executable frontend code.

Preserve all existing application data during interface changes.

Store interface configurations persistently and maintain version history.

Support voice-controlled undo, reset, and restoration of previous interface configurations.

Keep essential accessibility controls and the floating microphone accessible even after personalization.

## 10. Persistent personal memory engine

Implement structured, user-controlled personal memory.

Store the following information with appropriate user consent:

- Preferred language.
- Interface preferences.
- Personal relationships.
- Contact nicknames.
- Important dates.
- Daily routines.
- Recurring responsibilities.
- Frequently used actions.
- User-requested memories.
- Incomplete tasks.
- Personalized vocabulary.

Separate short-term conversational context from persistent personal memory.

Retrieve only relevant memories when processing a request.

Allow users to view, modify, correct, and delete saved memories through voice or touch.

Do not automatically store every conversation or retain unnecessary audio recordings.

The application should become more personalized over time without sacrificing privacy.

## 11. Proactive intelligence and automation engine

Drishti should not always wait for users to issue commands.

Implement an event-driven scheduling and automation engine.

Support natural-language rules that can be converted into structured triggers, conditions, actions, schedules, and exceptions.

Support time-based triggers, recurring events, task completion status, missed reminders, upcoming appointments, and supported external events.

For example, if a user asks to receive another reminder whenever a task remains incomplete after 30 minutes, store and execute that rule persistently.

Automation rules should be editable, pausable, deletable, and understandable to non-technical users.

Prevent infinite reminder loops and duplicate notifications.

Allow users to configure quiet hours, reminder frequency, and proactive assistance preferences.

The system should intelligently assist users with unfinished activities while avoiding excessive or unwanted interruptions.

## 12. Onboarding experience

Create a voice-first onboarding flow.

On first launch, greet the user and allow them to select their preferred language through speech or touch.

Conversationally collect optional information about their accessibility needs, important contacts, daily routines, and interface preferences.

Do not require lengthy registration forms.

Generate the initial personalized dashboard based on the information provided.

Request microphone, contacts, notifications, and other device permissions only when necessary, clearly explaining their purpose.

Users must be able to skip optional onboarding steps and change preferences later.

## 13. Error handling and conversational recovery

Implement robust recovery for:

- Background noise.
- Misheard speech.
- Ambiguous instructions.
- Missing information.
- Unsupported actions.
- Multiple matching contacts.
- Invalid dates and times.
- Internet connectivity failures.
- API errors.
- Permission denial.
- Partial task execution.

Preserve correctly understood instructions while clarifying ambiguous portions.

If a user corrects one parameter, update the corresponding pending action rather than restarting the conversation.

When voice recognition repeatedly fails, provide accessible touch and text alternatives.

Maintain offline access to locally stored contacts, tasks, notes, reminders, memories, and interface preferences.

Clearly distinguish unavailable cloud-based functionality from supported offline functionality.

## 14. Security, privacy, and action validation

Treat AI-generated instructions as untrusted until validated.

Enforce tool-level permissions, typed parameter validation, and execution constraints.

Require confirmation before consequential actions, including calls, sending messages, deleting information, and changing important settings.

Never execute unsupported or unauthorized operations.

Store credentials securely, protect personal data, and minimize information sent to external AI providers.

Provide a user-visible action history and memory management interface.

Do not create misleading success messages or present simulated integrations as real functionality.

## 15. Database architecture

Create structured database models for:

- Users and preferences.
- Contacts and relationships.
- Alarms and reminders.
- Tasks and dependencies.
- Calendar events.
- Notes and shopping lists.
- Expenses.
- Personal memories.
- Automation rules.
- Notifications.
- UI configurations and version history.
- Conversation sessions.
- Tool execution records.
- Action history.
- Connected services.

Use persistent storage so application data remains available after closing and reopening the application.

Include schema migrations, validation, and appropriate indexing.

## 16. Demonstration scenario

The final application must support the following end-to-end demonstration.

A new user selects Hindi and starts a continuous conversation using the floating microphone button.

The user asks to save their son's contact, create a recurring medicine reminder, schedule a doctor's appointment, organize tomorrow's tasks, and simplify the home screen using larger buttons.

Drishti identifies the separate intentions, requests missing details, confirms important information, executes the actions, remembers the family relationship, and dynamically updates the dashboard.

Without ending the voice session, the user navigates to contacts, modifies the selected contact through speech, changes a reminder, and requests a different interface language.

The application performs and displays these changes immediately.

After restarting the application, all saved data, reminders, relationships, preferences, and interface configurations should remain available.

## 17. Testing and acceptance criteria

The prototype is considered functional only if it demonstrates:

- Actual microphone input and spoken responses.
- Continuous voice interaction while navigating screens.
- Hindi, Marathi, Gujarati, English, and mixed-language test interactions.
- Context-aware references to visible application items.
- Multi-intent understanding and tool execution.
- Working contact and relationship management.
- Actual scheduled notifications.
- Persistent task planning and reminders.
- Dynamic interface generation and restoration.
- Personal memory retrieval and correction.
- Conditional automation.
- User confirmation before consequential actions.
- Recovery from ambiguous or misheard commands.
- Persistence after restarting the application.

Write unit tests for tool validation, scheduling, automation conditions, memory operations, date parsing, and UI schema validation.

Write integration tests for multi-step execution, conversation corrections, duplicate prevention, and action failure recovery.

Test the voice flow using multiple speakers, regional accents, background noise, and mixed languages.

## 18. Development instructions

First, inspect the existing repository and development environment.

Create a clear implementation plan, architecture, database schema, tool registry, and project structure.

Then implement the application incrementally in the following order:

Phase 1: Project foundation, database, navigation, accessible UI, and functional core modules.

Phase 2: Floating voice controller, real-time voice integration, tool calling, contextual intelligence, and actual action execution.

Phase 3: Dynamic UI generation, persistent personal memory, proactive reminders, conditional automation, and multilingual personalization.

Phase 4: Native integrations, error recovery, security, testing, performance optimization, and deployment.

Do not stop after creating the architecture or frontend.

Implement actual backend logic and connect every relevant frontend component to its corresponding functionality.

Avoid placeholder buttons, fake AI responses, unnecessary mock data, and incomplete modules. Optional demo data must be clearly labelled.

Where actual hardware permissions, API credentials, or third-party access are unavailable, implement the supported integration path and explicitly document the limitation.

Provide a complete README containing setup instructions, environment variables, architecture documentation, Android build instructions, Docker instructions, testing commands, and a list of implemented features and known limitations.

Run available tests and resolve build errors before declaring the prototype complete.

Prioritize a reliable, working end-to-end experience over adding numerous unfinished features.

The final product should feel like an intelligent digital environment that users can naturally communicate with, operate, personalize, and trust.

PROJECT NAME: Drishti.

TAGLINE: You don't need to learn technology. Technology learns you.