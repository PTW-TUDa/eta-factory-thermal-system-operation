within ETAFactoryThemalSupplySystems;
model ETA_HNHT_HNLT
  extends ThermalSystemsControlLib.BaseClasses.Icons.Applications_Icon;
  ETAFactoryThemalSupplySystems.ThermalNetworks.HNHT HNHT(
    T_start=T_start_HNHT,
    BufferStorage_T_start_lower=BufferHNHT_T_start_lower,
    BufferStorage_T_start_mid=BufferHNHT_T_start_mid,
    BufferStorage_T_start_upper=BufferHNHT_T_start_upper,
    VSIStorageSystem_T_start_lower=ActiveStorageHNHT_T_start_lower,
    VSIStorageSystem_T_start_mid=ActiveStorageHNHT_T_start_mid,
    VSIStorageSystem_T_start_upper=ActiveStorageHNHT_T_start_upper,
    HNHT_Consumer(
      idealConsumer_DefinedMassFlow(
        firstOrder1(y(stateSelect=StateSelect.always)))),
    redeclare package Medium = Medium)                                                                  annotation (Placement(transformation(extent={{-90,0},{-70,20}})));

  ETAFactoryThemalSupplySystems.ThermalNetworks.HNHT_HNLT HNHT_HNLT(
    redeclare package Medium = Medium,
    HeatExchanger1System(
      PU315(
        pump_Physical(
          firstOrder(y(stateSelect=StateSelect.always)))),
      RV315(
        threeWayValve_Physical(
          firstOrder(y(stateSelect=StateSelect.always))))))         annotation (Placement(transformation(extent={{-50,0},{-30,20}})));
  ETAFactoryThemalSupplySystems.ThermalNetworks.HNLT HNLT(
    T_start=T_start_HNLT,
    T_start_lower_HNLT=BufferHNLT_T_start_lower,
    T_start_mid_HNLT=BufferHNLT_T_start_mid,
    T_start_upper_HNLT=BufferHNLT_T_start_upper,
    T_start_ActiveStorage_lower_HNLT=ActiveStorageHNLT_T_start_lower,
    T_start_ActiveStorage_mid_HNLT=ActiveStorageHNLT_T_start_mid,
    T_start_ActiveStorage_upper_HNLT=ActiveStorageHNLT_T_start_upper,
    redeclare package Medium = Medium)                                                                  annotation (Placement(transformation(extent={{-10,0},{10,20}})));
  Strategies.Strategy.StrategyController_HNHT_HNLT                     Strategy annotation (Placement(transformation(extent={{-10,60},{10,80}})));
  ETAFactoryThemalSupplySystems.ThermalNetworks.Ambient Ambient annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=270,
        origin={0,-50})));
  ThermalNetworks.HNLT_CN_simple HNLT_CN(
    redeclare package Medium = Medium,
    port_a_HNLT_producer_return(redeclare package Medium = Medium),
    port_a_HNLT_consumer_feed(redeclare package Medium = Medium),
    port_b_HNLT_producer_feed(redeclare package Medium = Medium),
    T_start_HNLT=T_start_HNLT)
                           annotation (Placement(transformation(extent={{30,0},{50,20}})));
  Modelica.Blocks.Interfaces.RealInput T_ambient "Connector of Real input signal 1" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={0,-120})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_StaticHeating "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-420,-120})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_CentralMachineHeatingHNHT "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-340,-120})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_Compressor "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-180,-120})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_UnderfloorHeating annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={40,-120})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_InnerCapillaryTubeMats annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={120,-120})));
  parameter Modelica.Units.SI.Temperature T_start_HNHT=338.15 "Start value of boundaries and volumes HNHT";
  parameter Modelica.Media.Interfaces.Types.Temperature BufferHNHT_T_start_lower=328.15 "Start value of temperature";
  parameter Modelica.Media.Interfaces.Types.Temperature BufferHNHT_T_start_mid=333.15 "Start value of temperature";
  parameter Modelica.Media.Interfaces.Types.Temperature BufferHNHT_T_start_upper=338.15 "Start value of temperature";
  parameter Modelica.Units.SI.Temperature ActiveStorageHNHT_T_start_lower=333.15 "Start value for lower temperature";
  parameter Modelica.Units.SI.Temperature ActiveStorageHNHT_T_start_mid=338.15 "Start value for lower temperature";
  parameter Modelica.Units.SI.Temperature ActiveStorageHNHT_T_start_upper=343.15 "Start value for upper temperature";
  parameter Modelica.Media.Interfaces.Types.Temperature BufferHNLT_T_start_lower=318.15 "Start value of temperature";
  parameter Modelica.Media.Interfaces.Types.Temperature BufferHNLT_T_start_mid=323.15 "Start value of temperature";
  parameter Modelica.Media.Interfaces.Types.Temperature BufferHNLT_T_start_upper=323.15 "Start value of temperature";
  parameter Modelica.Units.SI.Temperature ActiveStorageHNLT_T_start_lower=318.15 "Start value for lower temperature";
  parameter Modelica.Units.SI.Temperature ActiveStorageHNLT_T_start_mid=320.65 "Start value for lower temperature";
  parameter Modelica.Units.SI.Temperature ActiveStorageHNLT_T_start_upper=323.15 "Start value for upper temperature";
  parameter Modelica.Units.SI.Temperature T_start_HNLT=313.15  "Start temperature of volumes";
  Modelica.Blocks.Interfaces.RealInput fVolumeFlowRate_StaticHeating "Prescribed mass flow rate" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-380,-120})));
  Modelica.Blocks.Interfaces.RealInput fVolumeFlowRate_CentralMachineHeatingHNHT "Prescribed mass flow rate" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-300,-120})));
  Modelica.Blocks.Interfaces.RealInput fVolumeFlowRate_UnderfloorHeating "Prescribed mass flow rate" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={80,-120})));
  Modelica.Blocks.Interfaces.RealInput bProductionModeActivated "Connector of Real input signal" annotation (Placement(transformation(extent={{-460,20},{-420,60}})));
  Modelica.Blocks.Interfaces.RealInput bHeatingModeActivated "Connector of Real input signal" annotation (Placement(transformation(extent={{-460,-20},{-420,20}})));
  replaceable package Medium = ThermalSystemsControlLib.BaseClasses.Media.Water constrainedby Modelica.Media.Water.ConstantPropertyLiquidWater
                                                                                annotation (choicesAllMatching=true);
  Modelica.Blocks.Interfaces.RealInput hour "Connector of Real input signal used as measurement signal" annotation (Placement(transformation(extent={{-460,80},{-420,120}})));
  Modelica.Blocks.Interfaces.RealInput fVolumeFlowRate_Compressor "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-140,-120})));
  Modelica.Blocks.Interfaces.RealInput fVolumeFlowRate_InnerCapillaryTubeMats annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={160,-120})));
  Modelica.Blocks.Interfaces.RealInput fVolumeFlow_CentralMachineSupplyHNLT "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-220,-120})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_CentralMachineSupplyHNLT "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-260,-120})));

equation
  connect(Ambient.ambientState, HNHT.ambientState) annotation (Line(points={{0,-39},{0,-20},{-80,-20},{-80,-1}},                       color={0,0,0}));
  connect(Strategy.ambientState, HNHT.ambientState) annotation (Line(points={{0,81},{0,84},{-110,84},{-110,-20},{-80,-20},{-80,-1}}));
  connect(HNLT.ambientState, HNHT.ambientState) annotation (Line(points={{0,-1},{0,-20},{-80,-20},{-80,-1}}));
  connect(HNHT.controlAutomatic, Strategy.hnhtControl) annotation (Line(points={{-85,21},{-85,59},{-14,59}},color={0,0,0}));
  connect(HNHT.localState1, Strategy.hnhtState) annotation (Line(points={{-75,21},{-75,50},{-10,50},{-10,59}},
                                                                                                           color={0,0,0}));
  connect(HNHT_HNLT.controlAutomatic, Strategy.hnhtHnltLinkageControl) annotation (Line(points={{-40,21},{-40,40},{-6,40},{-6,59}},
                                                                                                                                  color={0,0,0}));
  connect(Strategy.hnltControl, HNLT.controlAutomatic) annotation (Line(points={{2,59},{2,21},{5,21}},    color={0,0,0}));
  connect(Strategy.hnltState, HNLT.localState1) annotation (Line(points={{-2,59},{-2,21},{-5,21}},
                                                                                                color={0,0,0}));
  connect(HNLT_CN.ambientState, HNHT.ambientState) annotation (Line(points={{40,-1},{40,-20},{-80,-20},{-80,-1}}));
  connect(Strategy.bProductionModeActivated, bProductionModeActivated) annotation (Line(points={{-12,72},{-400,72},{-400,40},{-440,40}},
                                                                                                                    color={0,0,127}));
  connect(Strategy.bHeatingModeActivated, bHeatingModeActivated) annotation (Line(points={{-12,68},{-380,68},{-380,0},{-440,0}},color={0,0,127}));
  connect(HNHT.port_consumer_feed, HNHT_HNLT.port_a_HNHT_consumer_feed) annotation (Line(points={{-62,16},{-50,16}}, color={0,127,255}));
  connect(HNHT.port_consumer_return, HNHT_HNLT.port_b_HNHT_consumer_return) annotation (Line(points={{-61.8,4},{-50,4}}, color={0,127,255}));
  connect(HNHT.port_producer_return, HNHT_HNLT.port_HNHT_producer_return) annotation (Line(points={{-62,0},{-50,0}}, color={0,127,255}));
  connect(HNHT.port_producer_feed, HNHT_HNLT.port_HNHT_producer_feed) annotation (Line(points={{-62,20},{-50,20}}, color={0,127,255}));
  connect(Ambient.T_ambient, T_ambient) annotation (Line(points={{0,-62},{0,-120}}, color={0,0,127}));
  connect(Strategy.hour, hour) annotation (Line(points={{-11.8,78},{-300,78},{-300,100},{-440,100}}, color={0,0,127}));
  connect(HNLT_CN.fVolumeFlowRate_InnerCapillaryTubeMats, fVolumeFlowRate_InnerCapillaryTubeMats) annotation (Line(points={{48.6,-2},{48.6,-60},{160,-60},{160,-120}}, color={0,0,127}));
  connect(HNLT_CN.fHeatFlowRate_InnerCapillaryTubeMats, fHeatFlowRate_InnerCapillaryTubeMats) annotation (Line(points={{45,-2},{44,-2},{44,-64},{120,-64},{120,-120}}, color={0,0,127}));
  connect(HNLT_CN.fVolumeFlowRate_UnderfloorHeating, fVolumeFlowRate_UnderfloorHeating) annotation (Line(points={{37.6,-2},{37.6,-70},{80,-70},{80,-120}}, color={0,0,127}));
  connect(fHeatFlowRate_UnderfloorHeating, HNLT_CN.fHeatFlowRate_UnderfloorHeating) annotation (Line(points={{40,-120},{40,-80},{34,-80},{34,-2}}, color={0,0,127}));
  connect(HNLT.fVolumeFlow_Compressor, fVolumeFlowRate_Compressor) annotation (Line(points={{-3,-2},{-4,-2},{-4,-72},{-140,-72},{-140,-120}}, color={0,0,127}));
  connect(HNLT.fHeatFlowRate_Compressor, fHeatFlowRate_Compressor) annotation (Line(points={{-7,-2},{-7,-68},{-180,-68},{-180,-120}}, color={0,0,127}));
  connect(HNLT.fVolumeFlow_CentralMachineSupply, fVolumeFlow_CentralMachineSupplyHNLT) annotation (Line(points={{-12,-2},{-12,-34},{-220,-34},{-220,-120}}, color={0,0,127}));
  connect(HNLT.fHeatFlowRate_CentralMachineSupply, fHeatFlowRate_CentralMachineSupplyHNLT) annotation (Line(points={{-15.4,-2},{-24,-2},{-24,-32},{-260,-32},{-260,-120}}, color={0,0,127}));
  connect(HNHT.fHeatFlowRate_StaticHeating, fHeatFlowRate_StaticHeating) annotation (Line(points={{-88,-2},{-94,-2},{-94,0},{-420,0},{-420,-120}}, color={0,0,127}));
  connect(fVolumeFlowRate_StaticHeating, HNHT.fVolumeFlow_StaticHeating) annotation (Line(points={{-380,-120},{-380,-8},{-84,-8},{-84,-2}}, color={0,0,127}));
  connect(HNHT.fHeatFlowRate_CentralMachineHeating, fHeatFlowRate_CentralMachineHeatingHNHT) annotation (Line(points={{-70.4,-2},{-70,-2},{-70,-14},{-340,-14},{-340,-120}}, color={0,0,127}));
  connect(HNHT.fVolumeFlow_CentralMachineHeating, fVolumeFlowRate_CentralMachineHeatingHNHT) annotation (Line(points={{-64.8,-2},{-66,-2},{-66,-20},{-300,-20},{-300,-120}}, color={0,0,127}));
  connect(HNLT_CN.port_a_HNLT_producer_return, HNLT.port_b_HNLT_CN_producer_return) annotation (Line(points={{30,0},{10,0}}, color={0,127,255}));
  connect(HNLT_CN.port_b_HNLT_consumer_return, HNLT.port_a_HNLT_CN_consumer_return) annotation (Line(points={{30,4},{10,4}}, color={0,127,255}));
  connect(HNLT.port_b_HNLT_CN_consumer_feed, HNLT_CN.port_a_HNLT_consumer_feed) annotation (Line(points={{10,16},{30,16}}, color={0,127,255}));
  connect(HNLT.port_a_HNLT_CN_producer_feed, HNLT_CN.port_b_HNLT_producer_feed) annotation (Line(points={{10,20},{30,20}}, color={0,127,255}));
  connect(HNLT.port_a_HNHT_HNLT_producer_feed, HNHT_HNLT.port_b_HNLT_producer_feed) annotation (Line(points={{-10,20},{-30,20}}, color={0,127,255}));
  connect(HNLT.port_b_HNHT_HNLT_consumer_feed, HNHT_HNLT.port_a_HNLT_consumer_feed) annotation (Line(points={{-10,16},{-30,16}}, color={0,127,255}));
  connect(HNHT_HNLT.port_b_HNLT_consumer_return, HNLT.port_a_HNHT_HNLT_consumer_return) annotation (Line(points={{-30,4},{-10,4}}, color={0,127,255}));
  connect(HNHT_HNLT.port_a_HNLT_producer_return, HNLT.port_b_HNHT_HNLT_producer_return) annotation (Line(points={{-30,0},{-10,0}}, color={0,127,255}));
  annotation (Icon(coordinateSystem(preserveAspectRatio=false,
        extent={{-420,-100},{240,100}},
        grid={2,2})),                                            Diagram(coordinateSystem(preserveAspectRatio=false,
        extent={{-420,-100},{240,100}},
        grid={2,2})),
    experiment(
      StopTime=86400,
      Interval=29.999988,
      Tolerance=1e-05,
      __Dymola_fixedstepsize=0.001,
      __Dymola_Algorithm="Cvode"),
    __Dymola_experimentFlags(Advanced(
        InlineMethod=0,
        InlineOrder=2,
        InlineFixedStep=0.001)),
    Documentation(info="<html>
<p>This model represents the coupled high-temperature (HNHT) and low-temperature (HNLT) heating networks of the ETA Research Factory. The networks are connected by the detailed HNHT_HNLT linkage. A simplified HNLT_CN branch connects the underfloor heating and inner capillary tube mats to HNLT during the heating period. The cooling network (CN) itself and the detailed HNLT_CN linkage are not included.</p>
<p>The following producer, storage, and coupling systems are modeled in detail and controlled by the integrated strategy:</p>
<ul>
<li>HNHT: CHP1, CHP2, condensing boiler, stratified buffer storage, and VSI storage system.</li>
<li>HNHT_HNLT: HeatPump1 and HeatExchanger1.</li>
<li>HNLT: stratified buffer storage, HVFA storage system, and outer capillary tube mats.</li>
</ul>
<p>The remaining thermal loads are represented by ideal consumers. Their heat-flow rates (kW) and volume-flow rates (m3/h) are supplied as external inputs:</p>
<ul>
<li>HNHT: StaticHeating and CentralMachineHeating.</li>
<li>HNLT: CentralMachineSupply and Compressor.</li>
<li>Simplified HNLT_CN branch: UnderfloorHeating and InnerCapillaryTubeMats.</li>
</ul>
<p>The external volume-flow signals are converted internally from m3/h to kg/s using a factor of 1/3.6, assuming water with a density of approximately 1000 kg/m3.</p>
<p>Additional model inputs are:</p>
<ul>
<li><code>bProductionModeActivated</code> (0/1): selects the production-mode temperature targets and permission limits.</li>
<li><code>bHeatingModeActivated</code> (0/1): provides the seasonal heating-mode state to the strategy.</li>
<li><code>T_ambient</code>: ambient air temperature.</li>
<li><code>hour</code>: time of day used by the automatic control strategy.</li>
</ul>
<p>The propagated top-level parameters define the initial temperatures at simulation start (<code>t=0</code>) for the HNHT and HNLT network volumes, buffer storages, and active storage systems. Component constants and parameter-identification settings remain defined in the respective submodels.</p>
<p>The model can be exported as an FMU and integrated into simulation and control environments.</p>
</html>"));
end ETA_HNHT_HNLT;
