module Protocol.Hl7Fhir exposing
    ( FhirObservation
    , buildObservation
    , encodeFhirObservation
    , exportPatientBundleJson
    , loincDiastolicBp
    , loincEndTidalCo2
    , loincHeartRate
    , loincOxygenSaturation
    , loincSystolicBp
    )

{-| Health Level Seven (HL7) Fast Healthcare Interoperability Resources (FHIR) R4 export.
Formats bedside clinical observations into FHIR JSON with Logical Observation Identifiers
Names and Codes (LOINC) and Unified Code for Units of Measure (UCUM) codings.
-}

import Dsp.Types exposing (Timestamp)
import Json.Encode as Encode
import Simulation.Patient as Patient


{-| Standard clinical LOINC identifiers.
-}
loincHeartRate : String
loincHeartRate =
    "8867-4"


loincSystolicBp : String
loincSystolicBp =
    "8480-6"


loincDiastolicBp : String
loincDiastolicBp =
    "8462-4"


loincOxygenSaturation : String
loincOxygenSaturation =
    "59408-5"


loincEndTidalCo2 : String
loincEndTidalCo2 =
    "19889-5"


{-| Structured FHIR observation container.
-}
type alias FhirObservation =
    { id : String
    , status : String
    , loincCode : String
    , display : String
    , valueQuantity : Float
    , unit : String
    , ucumCode : String
    , effectiveTimestamp : Timestamp
    }


{-| Build a standardized FHIR observation record.
-}
buildObservation : String -> String -> String -> Float -> String -> String -> Timestamp -> FhirObservation
buildObservation id code name val unit ucum ts =
    { id = id
    , status = "final"
    , loincCode = code
    , display = name
    , valueQuantity = val
    , unit = unit
    , ucumCode = ucum
    , effectiveTimestamp = ts
    }


{-| Encode an observation into FHIR JSON.
-}
encodeFhirObservation : FhirObservation -> Encode.Value
encodeFhirObservation obs =
    Encode.object
        [ ( "resourceType", Encode.string "Observation" )
        , ( "id", Encode.string obs.id )
        , ( "status", Encode.string obs.status )
        , ( "code"
          , Encode.object
                [ ( "coding"
                  , Encode.list identity
                        [ Encode.object
                            [ ( "system", Encode.string "http://loinc.org" )
                            , ( "code", Encode.string obs.loincCode )
                            , ( "display", Encode.string obs.display )
                            ]
                        ]
                  )
                ]
          )
        , ( "valueQuantity"
          , Encode.object
                [ ( "value", Encode.float obs.valueQuantity )
                , ( "unit", Encode.string obs.unit )
                , ( "system", Encode.string "http://unitsofmeasure.org" )
                , ( "code", Encode.string obs.ucumCode )
                ]
          )
        , ( "effectiveDateTime", Encode.string (isoDateTime obs.effectiveTimestamp) )
        ]


{-| Export all patient vitals as a FHIR R4 Bundle JSON string.
-}
exportPatientBundleJson : Patient.PatientProfile -> Timestamp -> String
exportPatientBundleJson patient ts =
    let
        obsHr =
            buildObservation (patient.id ++ "-hr") loincHeartRate "Heart Rate" patient.baselineHeartRateBpm "beats/min" "/min" ts

        obsSys =
            buildObservation (patient.id ++ "-sys") loincSystolicBp "Systolic Blood Pressure" patient.baselineSystolicMmhg "mmHg" "mm[Hg]" ts

        obsDia =
            buildObservation (patient.id ++ "-dia") loincDiastolicBp "Diastolic Blood Pressure" patient.baselineDiastolicMmhg "mmHg" "mm[Hg]" ts

        obsSpo2 =
            buildObservation (patient.id ++ "-spo2") loincOxygenSaturation "Oxygen Saturation" patient.baselineSpo2Percent "%" "%" ts

        obsEtco2 =
            buildObservation (patient.id ++ "-etco2") loincEndTidalCo2 "End-Tidal Carbon Dioxide" patient.baselineEtco2Mmhg "mmHg" "mm[Hg]" ts

        entries =
            [ obsHr, obsSys, obsDia, obsSpo2, obsEtco2 ]
                |> List.map
                    (\obs ->
                        Encode.object
                            [ ( "fullUrl", Encode.string ("urn:uuid:" ++ obs.id) )
                            , ( "resource", encodeFhirObservation obs )
                            ]
                    )

        bundle =
            Encode.object
                [ ( "resourceType", Encode.string "Bundle" )
                , ( "id", Encode.string ("bundle-" ++ patient.id) )
                , ( "type", Encode.string "transaction" )
                , ( "entry", Encode.list identity entries )
                ]
    in
    Encode.encode 2 bundle


{-| Format a millisecond timestamp as a FHIR dateTime in UTC.

FHIR dateTime values use the ISO form YYYY-MM-DDThh:mm:ssZ, with an optional
fractional second. A bare millisecond count such as "1700000000000ms" is not a
valid dateTime.
-}
isoDateTime : Timestamp -> String
isoDateTime timestamp =
    let
        totalMs =
            round timestamp

        dayMs =
            86400000

        days =
            floorDiv totalMs dayMs

        msOfDay =
            totalMs - days * dayMs

        -- Civil date from days since 1970-01-01 (Howard Hinnant's algorithm).
        z =
            days + 719468

        era =
            floorDiv (if z >= 0 then
                        z

                      else
                        z - 146096
                     ) 146097

        doe =
            z - era * 146097

        yoe =
            (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365

        doy =
            doe - (365 * yoe + yoe // 4 - yoe // 100)

        mp =
            (5 * doy + 2) // 153

        day =
            doy - (153 * mp + 2) // 5 + 1

        month =
            if mp < 10 then
                mp + 3

            else
                mp - 9

        year =
            yoe + era * 400 + (if month <= 2 then
                                1

                               else
                                0
                              )

        hour =
            msOfDay // 3600000

        minute =
            modBy 60 (msOfDay // 60000)

        second =
            modBy 60 (msOfDay // 1000)

        millis =
            modBy 1000 msOfDay

        fraction =
            if millis == 0 then
                ""

            else
                "." ++ pad 3 millis
    in
    pad 4 year ++ "-" ++ pad 2 month ++ "-" ++ pad 2 day ++ "T" ++ pad 2 hour ++ ":" ++ pad 2 minute ++ ":" ++ pad 2 second ++ fraction ++ "Z"


floorDiv : Int -> Int -> Int
floorDiv n d =
    let
        q =
            n // d
    in
    if modBy d n /= 0 && n < 0 then
        q - 1

    else
        q


pad : Int -> Int -> String
pad width n =
    String.padLeft width '0' (String.fromInt n)
