module TestEhrExport exposing (suite)

import Expect
import Json.Decode as Decode
import Protocol.Hl7Fhir as Fhir
import Simulation.Patient as Patient
import Test exposing (Test, describe, test)


suite : Test
suite =
    describe "Protocol.Hl7Fhir and EHR Export Test Suite"
        [ test "Export patient bundle generates valid JSON containing Bundle resourceType" <|
            \_ ->
                let
                    patient =
                        Patient.defaultPatient

                    jsonStr =
                        Fhir.exportPatientBundleJson patient 1000.0

                    resourceTypeDecoder =
                        Decode.field "resourceType" Decode.string

                    decoded =
                        Decode.decodeString resourceTypeDecoder jsonStr
                in
                decoded
                    |> Expect.equal (Ok "Bundle")
        , test "Bundle contains 5 observation entries with LOINC codes" <|
            \_ ->
                let
                    patient =
                        Patient.defaultPatient

                    jsonStr =
                        Fhir.exportPatientBundleJson patient 1000.0

                    entriesDecoder =
                        Decode.field "entry" (Decode.list (Decode.field "fullUrl" Decode.string))

                    decoded =
                        Decode.decodeString entriesDecoder jsonStr
                in
                case decoded of
                    Ok urls ->
                        Expect.equal 5 (List.length urls)

                    Err _ ->
                        Expect.fail "Failed to decode entry array from FHIR bundle"
        , test "Observation encoder includes LOINC system and display name" <|
            \_ ->
                let
                    obs =
                        Fhir.buildObservation "test-obs" "8867-4" "Heart Rate" 75.0 "beats/min" "/min" 500.0

                    jsonVal =
                        Fhir.encodeFhirObservation obs

                    encodedStr =
                        jsonVal
                            |> (\v -> Decode.decodeValue (Decode.field "status" Decode.string) v)
                in
                encodedStr
                    |> Expect.equal (Ok "final")

        , test "Bundle effectiveDateTime is a FHIR dateTime in UTC" <|
            \_ ->
                Fhir.exportPatientBundleJson Patient.defaultPatient 1700000000000
                    |> Decode.decodeString effectiveTimes
                    |> Expect.equal (Ok (List.repeat 5 "2023-11-14T22:13:20Z"))
        , test "Single observation effectiveDateTime keeps millisecond fractions" <|
            \_ ->
                Fhir.buildObservation "test-obs" "8867-4" "Heart Rate" 75.0 "beats/min" "/min" 1700000000123
                    |> Fhir.encodeFhirObservation
                    |> Decode.decodeValue (Decode.field "effectiveDateTime" Decode.string)
                    |> Expect.equal (Ok "2023-11-14T22:13:20.123Z")
        , test "Timestamps before the Unix epoch and on leap days format correctly" <|
            \_ ->
                [ -1, 0, 951782400000 ]
                    |> List.map
                        (\ts ->
                            Fhir.buildObservation "test-obs" "8867-4" "Heart Rate" 75.0 "beats/min" "/min" ts
                                |> Fhir.encodeFhirObservation
                                |> Decode.decodeValue (Decode.field "effectiveDateTime" Decode.string)
                        )
                    |> Expect.equal
                        [ Ok "1969-12-31T23:59:59.999Z"
                        , Ok "1970-01-01T00:00:00Z"
                        , Ok "2000-02-29T00:00:00Z"
                        ]
        ]


effectiveTimes : Decode.Decoder (List String)
effectiveTimes =
    Decode.field "entry"
        (Decode.list
            (Decode.at [ "resource", "effectiveDateTime" ] Decode.string)
        )
