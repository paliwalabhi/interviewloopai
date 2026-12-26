// contract.json holds one example of each model the server sends. tests/api/test_web_contract.py
// keeps it equal to what the models produce, and this decodes each entry as the app would.

import { describe, expect, it } from "vitest";

import { decode, type Decoder } from "../api/decode";
import * as schemas from "../api/schemas";
import { decodeVoiceFrame } from "../voice/frames";
import contract from "./contract.json";

type Read = (value: unknown) => unknown;

const by =
  <T>(decoder: Decoder<T>): Read =>
  (value) =>
    decode(decoder, value);
const voice: Read = (value) => decodeVoiceFrame(JSON.stringify(value));

const event = by(schemas.eventDecoder);
const body = by(schemas.eventBodyDecoder);
const frame = by(schemas.frameDecoder);
const scorecard = by(schemas.scorecardDecoder);

// Parts of a scorecard have no decoder of their own, so they are decoded inside it.
const scorecardPart =
  (place: (part: unknown) => object, read: (card: schemas.EvaluatedScorecard) => unknown): Read =>
  (part) =>
    read(
      decode(schemas.scorecardDecoder, {
        ...contract.Scorecard,
        ...place(part),
      }) as schemas.EvaluatedScorecard,
    );
const inDimension = (part: object): object => ({
  dimensions: [{ ...contract.DimensionScore, ...part }],
});

const readers: Record<keyof typeof contract, Read> = {
  Turn: body,
  CodeSnapshot: body,
  TestRun: body,
  Diagram: body,
  Hint: body,
  PhaseEntered: body,
  SessionEnded: body,
  QuestionStarted: body,
  Probe: body,
  StatedNumber: body,
  IntegritySignal: body,
  Event: event,
  Health: by(schemas.healthDecoder),
  StageOut: by(schemas.stageDecoder),
  ProblemOut: by(schemas.problemDecoder),
  ProblemList: by(schemas.problemListDecoder),
  TestSuiteOut: by(schemas.testSuiteDecoder),
  StateOut: by(schemas.stateDecoder),
  EvaluationOut: by(schemas.evaluationDecoder),
  EvidenceOut: scorecardPart(
    (part) => ({ unscored_strengths: [{ text: "t", evidence: [part] }] }),
    (card) => card.unscored_strengths[0]?.evidence[0],
  ),
  RedirectOut: scorecardPart(
    (part) => ({ redirects: [part] }),
    (card) => card.redirects[0],
  ),
  StrengthOut: scorecardPart(
    (part) => ({ unscored_strengths: [part] }),
    (card) => card.unscored_strengths[0],
  ),
  MissingSignal: scorecardPart(
    (part) => inDimension({ why_not_higher: [part] }),
    (card) => card.dimensions[0]?.why_not_higher[0],
  ),
  SignalOut: scorecardPart(
    (part) => inDimension({ signals: [part] }),
    (card) => card.dimensions[0]?.signals[0],
  ),
  DimensionScore: scorecardPart(
    (part) => ({ dimensions: [part] }),
    (card) => card.dimensions[0],
  ),
  IntegrityOut: scorecardPart(
    (part) => ({ integrity: part }),
    (card) => card.integrity,
  ),
  OverallScore: scorecardPart(
    (part) => ({ overall: part }),
    (card) => card.overall,
  ),
  HiddenRan: scorecardPart(
    (part) => ({ hidden_tests: part }),
    (card) => card.hidden_tests,
  ),
  HiddenNotCounted: scorecardPart(
    (part) => ({ hidden_tests: part }),
    (card) => card.hidden_tests,
  ),
  QuestionScore: scorecardPart(
    (part) => ({ questions: [part] }),
    (card) => card.questions[0],
  ),
  Scorecard: scorecard,
  ScorecardFailed: scorecard,
  DisputeOut: by(schemas.disputeDecoder),
  NudgeOut: by(schemas.nudgeDecoder),
  RoundOut: by(schemas.roundDecoder),
  RoleOut: by(schemas.roleDecoder),
  RoleList: by(schemas.roleListDecoder),
  SessionOut: by(schemas.sessionDecoder),
  QuestionOut: by(schemas.questionDecoder),
  SessionSummary: by(schemas.sessionSummaryDecoder),
  SessionList: by(schemas.sessionListDecoder),
  FeedbackOut: by(schemas.feedbackDecoder),
  EventList: by(schemas.eventListDecoder),
  ErrorDetail: by(schemas.errorDetailDecoder),
  ErrorBody: by(schemas.errorBodyDecoder),
  Accepted: frame,
  Delta: frame,
  InterviewerSaid: frame,
  HintOffered: frame,
  HintGiven: frame,
  Withheld: frame,
  ErrorFrame: frame,
  Done: frame,
  VoiceReady: voice,
  Caption: voice,
  SayOut: voice,
  StopOut: voice,
  EventOut: voice,
  StateFrame: voice,
  FallbackOut: voice,
};

describe("the server's models", () => {
  it("each have a decoder here", () => {
    expect(Object.keys(contract).sort()).toEqual(Object.keys(readers).sort());
  });

  // A decoder reads a renamed field that may be null or left out as null or its default, and
  // does not fail. So every field it reads must also be in the example, with that value. Fields
  // the server has and the decoder does not read are allowed.
  it.each(Object.entries(contract))("%s decodes", (name, example) => {
    expect(example).toMatchObject(readers[name as keyof typeof contract](example) as object);
  });
});
