within ETAFactoryThemalSupplySystems;
model ETA_HNHT_Producers_Only "Model of HNHT_only but with simplified consumer models"
  extends ThermalSystemsControlLib.BaseClasses.Icons.Applications_Icon;
  ThermalNetworks.HNHT_Producers_Only                     HNHT(
    T_start=T_start,
    BufferStorage_T_start_lower=BufferStorage_T_start_lower,
    BufferStorage_T_start_mid=BufferStorage_T_start_mid,
    BufferStorage_T_start_upper=BufferStorage_T_start_upper,
    VSIStorageSystem_T_start_lower=VSIStorageSystem_T_start_lower,
    VSIStorageSystem_T_start_mid=VSIStorageSystem_T_start_mid,
    VSIStorageSystem_T_start_upper=VSIStorageSystem_T_start_upper,
    VSIStorageSystem_n_Seg_per_Valve=VSIStorageSystem_n_Seg_per_Valve,
    BufferStorage_n_Seg=BufferStorage_n_Seg,
    CHP1System_P_el_nominal=CHP1System_P_el_nominal,
    CHP1System_P_gas_nominal=CHP1System_P_gas_nominal,
    CHP1System_dp_nominal=CHP1System_dp_nominal,
    CHP2System_P_el_nominal=CHP2System_P_el_nominal,
    CHP2System_P_gas_nominal=CHP2System_P_gas_nominal,
    CHP2System_dp_nominal=CHP2System_dp_nominal,
    CondensingBoilerSystem_P_gas_nominal=CondensingBoilerSystem_P_gas_nominal,
    CondensingBoilerSystem_dp_nominal=CondensingBoilerSystem_dp_nominal,
    VSIStorageSystem_dp_nominal=VSIStorageSystem_dp_nominal,
    CHP1System_P_gas_calibration_factor=CHP1System_P_gas_calibration_factor,
    CHP2System_P_gas_calibration_factor=CHP2System_P_gas_calibration_factor,
    CondensingBoilerSystem_P_gas_calibration_factor=CondensingBoilerSystem_P_gas_calibration_factor,
    redeclare package Medium = Medium,
    use_PressureLoss=use_PressureLoss)                         annotation (Placement(transformation(extent={{-20,0},{0,20}})));
  ETAFactoryThemalSupplySystems.ThermalNetworks.Ambient Ambient annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=270,
        origin={-10,-30})));
  ETAFactoryThemalSupplySystems.Strategies.Strategy.StrategyController_HNHT_Only Strategy annotation (Placement(transformation(extent={{-20,40},{0,60}})));
  Modelica.Blocks.Interfaces.RealInput T_ambient "Connector of Real input signal" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-20,-120})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_StaticHeating "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-100,-120})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_CentralMachineHeating "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={20,-120})));
  parameter Modelica.Units.SI.Temperature T_start=313.15    "Start value of volume temperatures" annotation (Dialog(group="Temperatures"));
  parameter Modelica.Units.SI.Temperature BufferStorage_T_start_lower=323.15 "Start value of buffer storage lower temperature" annotation (Dialog(group="Temperatures"));
  parameter Modelica.Units.SI.Temperature BufferStorage_T_start_mid=328.15 "Start value of buffer storage mid temperature" annotation (Dialog(group="Temperatures"));
  parameter Modelica.Units.SI.Temperature BufferStorage_T_start_upper=338.15 "Start value of buffer storage upper temperature" annotation (Dialog(group="Temperatures"));
  parameter Modelica.Units.SI.Temperature VSIStorageSystem_T_start_lower=328.15 "Start value of active storage lower temperature" annotation (Dialog(group="Temperatures"));
  parameter Modelica.Units.SI.Temperature VSIStorageSystem_T_start_mid=333.15 "Start value of active storage mid temperature" annotation (Dialog(group="Temperatures"));
  parameter Modelica.Units.SI.Temperature VSIStorageSystem_T_start_upper=338.15 "Start value of active storage upper temperature" annotation (Dialog(group="Temperatures"));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_HeatExchanger1 annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={100,-120})));
  Modelica.Blocks.Interfaces.RealInput fVolumeFlow_HeatExchanger1 "Prescribed mass flow rate" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={140,-120})));
  Modelica.Blocks.Interfaces.RealInput bProductionModeActivated "Connector of Real input signal" annotation (Placement(transformation(extent={{-140,60},{-100,100}})));
  Modelica.Blocks.Interfaces.RealInput bHeatingModeActivated "Connector of Real input signal" annotation (Placement(transformation(extent={{-140,0},{-100,40}})));
  Modelica.Blocks.Interfaces.RealInput fVolumeFlow_StaticHeating "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-60,-120})));
  Modelica.Blocks.Interfaces.RealInput fVolumeFlow_CentralMachineHeating "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={60,-120})));
  parameter Modelica.Units.SI.Power CHP1System_P_el_nominal=6e3 "Nominal electrical power CHP1" annotation (Dialog(group="Parameter Identification"));
  parameter Modelica.Units.SI.Power CHP1System_P_gas_nominal=22.2e3 "Nominal gas consumption CHP1" annotation (Dialog(group="Parameter Identification"));
  parameter Modelica.Units.SI.PressureDifference CHP1System_dp_nominal=5000 "Nominal pressure drop CHP1" annotation (Dialog(group="Parameter Identification"));
  parameter Modelica.Units.SI.Power CHP2System_P_el_nominal=8.5e3 "Nominal electrical power CHP2" annotation (Dialog(group="Parameter Identification"));
  parameter Modelica.Units.SI.Power CHP2System_P_gas_nominal=30.1e3 "Nominal gas consumption CHP2" annotation (Dialog(group="Parameter Identification"));
  parameter Modelica.Units.SI.PressureDifference CHP2System_dp_nominal=5000 "Nominal pressure drop CHP2" annotation (Dialog(group="Parameter Identification"));
  parameter Modelica.Units.SI.Power CondensingBoilerSystem_P_gas_nominal=26e3 "Nominal gas consumption Condensing Boiler" annotation (Dialog(group="Parameter Identification"));
  parameter Modelica.Units.SI.PressureDifference CondensingBoilerSystem_dp_nominal=50000 "Nominal pressure drop Condensing Boiler" annotation (Dialog(group="Parameter Identification"));
  parameter Modelica.Units.SI.PressureDifference VSIStorageSystem_dp_nominal=20000 "Nominal pressure drop VSIStorage" annotation (Dialog(group="Parameter Identification"));
  parameter Integer VSIStorageSystem_n_Seg_per_Valve=3
                                             "Number of volume segments VSI Storage" annotation (Dialog(group="Constants"));
  parameter Integer BufferStorage_n_Seg=12 "Number of volume segments Buffer Storage" annotation (Dialog(group="Constants"));

  parameter Real CHP1System_P_gas_calibration_factor=1 "calibration factor for gas consumption" annotation (Dialog(group="Parameter Identification"));
  parameter Real CHP2System_P_gas_calibration_factor=1 "calibration factor for gas consumption" annotation (Dialog(group="Parameter Identification"));
  parameter Real CondensingBoilerSystem_P_gas_calibration_factor=1 "calibration factor for gas consumption" annotation (Dialog(group="Parameter Identification"));
  replaceable package Medium = ThermalSystemsControlLib.BaseClasses.Media.Water constrainedby Modelica.Media.Water.ConstantPropertyLiquidWater
                                                                                annotation (choicesAllMatching=true);
  parameter Boolean use_PressureLoss=true "= true to consider pressure loss";
equation
  connect(Ambient.ambientState, HNHT.ambientState) annotation (Line(points={{-10,-19},{-10,-1},{-10,-1}}, color={0,0,0}));
  connect(HNHT.controlAutomatic, Strategy.hnhtControl) annotation (Line(points={{-15,21},{-15,30.5},{-15,30.5},{-15,39}}, color={0,0,0}));
  connect(Strategy.hnhtState, HNHT.localState1) annotation (Line(points={{-5,39},{-5,30.5},{-5,30.5},{-5,21}}, color={0,0,0}));
  connect(Strategy.ambientState, Ambient.ambientState) annotation (Line(points={{-10,61},{-10,80},{-40,80},{-40,-19},{-10,-19}}, color={0,0,0}));
  connect(Ambient.T_ambient, T_ambient) annotation (Line(points={{-10,-42},{-10,-96},{-20,-96},{-20,-120}},
                                                                                        color={0,0,127}));
  connect(HNHT.fHeatFlowRate_StaticHeating, fHeatFlowRate_StaticHeating) annotation (Line(points={{-18,-2},{-100,-2},{-100,-120}},          color={0,0,127}));
  connect(HNHT.fHeatFlowRate_CentralMachineHeating, fHeatFlowRate_CentralMachineHeating) annotation (Line(points={{6.4,-2},{-2,-2},{-2,-16},{20,-16},{20,-120}},
                                                                                                                                              color={0,0,127}));
  connect(HNHT.fHeatFlowRate_HeatExchanger1, fHeatFlowRate_HeatExchanger1) annotation (Line(points={{-2,-2},{-2,-12},{100,-12},{100,-120}}, color={0,0,127}));
  connect(HNHT.fVolumeFlow_HeatExchanger1, fVolumeFlow_HeatExchanger1) annotation (Line(points={{2,-2},{2,-10},{140,-10},{140,-120}}, color={0,0,127}));
  connect(Strategy.bProductionModeActivated, bProductionModeActivated) annotation (Line(points={{-22,60},{-94,60},{-94,80},{-120,80}}, color={0,0,127}));
  connect(Strategy.bHeatingModeActivated, bHeatingModeActivated) annotation (Line(points={{-22,40},{-94,40},{-94,20},{-120,20}}, color={0,0,127}));
  connect(HNHT.fVolumeFlow_StaticHeating, fVolumeFlow_StaticHeating) annotation (Line(points={{-14,-2},{-14,-12},{-60,-12},{-60,-120}}, color={0,0,127}));
  connect(HNHT.fVolumeFlow_CentralMachineHeating, fVolumeFlow_CentralMachineHeating) annotation (Line(points={{12,-2},{12,-14},{60,-14},{60,-120}}, color={0,0,127}));
  annotation (Icon(coordinateSystem(preserveAspectRatio=false)), Diagram(coordinateSystem(preserveAspectRatio=false)),
    experiment(
      StopTime=86400,
      Interval=30,
      __Dymola_fixedstepsize=0.001,
      __Dymola_Algorithm="Cvode"),
    __Dymola_experimentFlags(Advanced(
        InlineMethod=0,
        InlineOrder=2,
        InlineFixedStep=0.001)),
    Documentation(info="<html>
<p><br>This model implements the HNHT use case of the ETA Research Factory. The producer systems (CHP1, CHP2, Condensing Boiler) are modeled in detail. The consumer systems are simplified modeled as ideal consumers with the mass flow and heat flow as inputs.</p>
<p>This model can be exported as a FMU and integrated in simulation environments.</p>
<p>Other model inputs are:</p>
<ul>
<li>bHeatingModeActivated (0/1)</li>
<li>bProductionModeActivated (0/1)</li>
<li>T_ambient</li>
</ul>
<p><br>Some model parameters are propagated. This includes the following categories:</p>
<ul>
<li>Temperatures: To be initialized at simulation start t=0</li>
<li>Parameter Identification: Parameters available for parameter identification.</li>
<li>Constants: Parameters can not be changed after compiling and therefore not available for parameter identification.</li>
</ul>
<p><br>The highest simulation speed was achieved with the Solver Cvode, which is already set as default.</p>
</html>"));
end ETA_HNHT_Producers_Only;
